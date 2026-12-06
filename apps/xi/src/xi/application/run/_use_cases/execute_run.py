import asyncio
import logging
from collections.abc import Callable, Coroutine
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    AsyncExitStack,
)
from functools import partial
from typing import Any

from ....domain.exceptions import ConflictError
from ....domain.run import ExecutionResult, Run, RunId, RunRepository, RunStatus
from ....domain.session import Session, SessionId, SessionRepository
from ....domain.session_job import RunSummarization
from ... import TransactionRunner, complete_before_cancellation
from ...exceptions import NotFoundError
from ...session_job import SessionJobQueue
from .._agent import CodingAgent, InferenceRequest
from .._context import Context
from .._context_service import ContextService

_logger = logging.getLogger(__name__)
_INTERRUPTED_TEXT = "Execution was interrupted."

OpenWorkspace = Callable[[RunId, Session], AbstractAsyncContextManager[None]]
WorkspaceOpening = Callable[[SessionId, RunId], AbstractContextManager[None]]


class ExecuteRun:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transactions: TransactionRunner,
        agent: CodingAgent,
        open_workspace: OpenWorkspace,
        workspace_opening: WorkspaceOpening,
        stop_tools: Callable[[RunId], Coroutine[Any, Any, None]],
        after_stopping_tools: Callable[[RunId], AbstractAsyncContextManager[None]],
        queue: SessionJobQueue,
        context: ContextService,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._transactions = transactions
        self._agent = agent
        self._open_workspace = open_workspace
        self._workspace_opening = workspace_opening
        self._stop_tools = stop_tools
        self._after_stopping_tools = after_stopping_tools
        self._queue = queue
        self._context = context

    async def execute(self, session_id: SessionId, run_id: RunId) -> RunStatus:
        run, session = await self._start(session_id, run_id)
        if session is None:
            return run.status

        try:
            context = await self._context.build(
                session_id, run_id, instruction=run.initial_instruction.prompt
            )
            output = await self._execute_in_workspace(run, session, context)
            result: ExecutionResult = "completed"
        except asyncio.CancelledError:
            result, output = "interrupted", _INTERRUPTED_TEXT
        except Exception as error:
            _logger.exception("Run %s failed", run_id.value)
            result, output = "failed", str(error)

        return await self._finish(run_id, result, output)

    async def _start(
        self, session_id: SessionId, run_id: RunId
    ) -> tuple[Run, Session | None]:
        started: tuple[Run, Session | None] | None = None

        async def reserve() -> None:
            nonlocal started
            started = await self._transactions.run(
                partial(self._begin, session_id, run_id)
            )

        # A cancellation during commit must not leave a reservation behind.
        try:
            await complete_before_cancellation(reserve())
        except asyncio.CancelledError:
            if started is not None and started[1] is not None:
                await self._finish(run_id, "interrupted", _INTERRUPTED_TEXT)
            raise
        assert started is not None
        return started

    async def _begin(
        self, session_id: SessionId, run_id: RunId
    ) -> tuple[Run, Session | None]:
        run = await self._runs.get_in_session(session_id, run_id)
        if run is None:
            raise NotFoundError("Run not found in this session.")
        if run.terminal:
            return run, None
        session = await self._sessions.get(session_id)
        if session is None:
            raise NotFoundError("Session not found.")
        if await self._runs.has_queued_before(run):
            raise ConflictError("An earlier queued run must execute first.")
        running = run.start()
        reserved = session.reserve_workspace(run_id)
        await self._runs.save(running)
        await self._sessions.save(reserved)
        return running, reserved

    async def _execute_in_workspace(
        self, run: Run, session: Session, context: Context
    ) -> str:
        stack = AsyncExitStack()
        try:
            with self._workspace_opening(session.id, run.id):
                await stack.enter_async_context(self._open_workspace(run.id, session))
            try:
                current = await self._runs.get(run.id)
                if current is None:
                    raise NotFoundError("Run not found.")
                if current.stop_requested:
                    raise asyncio.CancelledError
                return await self._agent.infer(
                    InferenceRequest(
                        run.id,
                        run.session_id,
                        run.initial_instruction.prompt,
                        tuple(repo.slug for repo in session.environment.repositories),
                        context,
                    )
                )
            finally:
                await complete_before_cancellation(self._stop_tools(run.id))
        finally:
            await complete_before_cancellation(stack.aclose())

    async def _finish(
        self, run_id: RunId, result: ExecutionResult, text: str
    ) -> RunStatus:
        async def settle() -> RunStatus:
            async with self._after_stopping_tools(run_id):
                return await self._transactions.run(
                    partial(self._settle, run_id, result, text)
                )

        try:
            return await complete_before_cancellation(settle())
        except asyncio.CancelledError:
            # Report the committed Run outcome even if a stop arrived during cleanup.
            run = await self._runs.get(run_id)
            if run is not None and run.terminal:
                return run.status
            raise

    async def _settle(
        self, run_id: RunId, result: ExecutionResult, text: str
    ) -> RunStatus:
        run = await self._runs.get(run_id)
        if run is None:
            raise NotFoundError("Run not found.")
        if run.terminal:
            return run.status
        session = await self._sessions.get(run.session_id)
        if session is None:
            raise NotFoundError("Session not found.")
        finished = run.finish(result, text)
        await self._runs.save(finished)
        await self._sessions.save(session.release_workspace(run_id))
        await self._queue.enqueue_next(run.session_id, RunSummarization(run.id))
        return finished.status

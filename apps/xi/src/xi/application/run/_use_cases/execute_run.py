import asyncio
import logging
from collections.abc import Callable, Coroutine
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    AsyncExitStack,
)
from typing import Any

from ....domain.run import ExecutionResult, Run, RunId, RunRepository
from ....domain.session import Session, SessionId, SessionRepository
from ....domain.session_job import RunSummarization
from ... import TransactionScope, complete_before_cancellation
from ...session_job import JobControl, JobResult, SessionJobQueue
from .._agent import CodingAgent, InferenceRequest
from .._context_service import ContextService

_logger = logging.getLogger(__name__)
_RETRY_INTERVAL = 0.25

OpenWorkspace = Callable[[RunId, Session], AbstractAsyncContextManager[None]]
WorkspaceOpening = Callable[[SessionId, RunId], AbstractContextManager[None]]


class ExecuteRun:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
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
        self._transaction_scope = transaction_scope
        self._agent = agent
        self._open_workspace = open_workspace
        self._workspace_opening = workspace_opening
        self._stop_tools = stop_tools
        self._after_stopping_tools = after_stopping_tools
        self._queue = queue
        self._context = context

    async def execute(
        self, session_id: SessionId, run_id: RunId, control: JobControl
    ) -> JobResult:
        while not control.cancelled.is_set():
            try:
                session = await self._begin(session_id, run_id)
                if session is not None:
                    break
                run = await self._runs.get_in_session(session_id, run_id)
                if run is None or run.status != "queued":
                    return JobResult("cancelled")
            except Exception:
                _logger.exception("Could not begin run %s", run_id.value)
            await asyncio.sleep(_RETRY_INTERVAL)
        else:
            return JobResult("interrupted" if control.shutting_down else "cancelled")

        closing_workspace = asyncio.Event()
        execution = asyncio.create_task(
            self._execute_in_workspace(run_id, session, closing_workspace)
        )
        cancelled = asyncio.create_task(control.cancelled.wait())
        try:
            await asyncio.wait(
                (execution, cancelled), return_when=asyncio.FIRST_COMPLETED
            )
            if (
                cancelled.done()
                and not execution.done()
                and not closing_workspace.is_set()
            ):
                execution.cancel()
            await asyncio.gather(execution, return_exceptions=True)
        finally:
            cancelled.cancel()
            await asyncio.gather(cancelled, return_exceptions=True)

        result, text = self._outcome(run_id, execution)
        while True:
            try:
                run = await self._finish(run_id, result, text)
            except Exception:
                _logger.exception("Could not settle run %s", run_id.value)
                if control.shutting_down:
                    raise
                await asyncio.sleep(_RETRY_INTERVAL)
            else:
                break

        if run.status in {"stopped", "cancelled"}:
            return JobResult("cancelled")
        return JobResult(result, None if result == "completed" else text)

    async def _begin(self, session_id: SessionId, run_id: RunId) -> Session | None:
        async with self._transaction_scope():
            run = await self._runs.get_in_session(session_id, run_id)
            if run is None or run.status != "queued":
                return None
            session = await self._sessions.get(session_id)
            if session is None:
                raise RuntimeError("A queued run must have a session.")
            if session.deleting or session.active_run_id is not None:
                return None
            reserved = session.reserve_workspace(run_id)
            await self._runs.save(run.start())
            await self._sessions.save(reserved)
            return reserved

    async def _execute_in_workspace(
        self, run_id: RunId, session: Session, closing_workspace: asyncio.Event
    ) -> str | None:
        run = await self._runs.get(run_id)
        if run is None or run.status != "running":
            return None
        async with AsyncExitStack() as stack:
            with self._workspace_opening(session.id, run_id):
                await stack.enter_async_context(self._open_workspace(run_id, session))
            try:
                return await self._infer(run_id, session)
            finally:
                closing_workspace.set()

    async def _infer(self, run_id: RunId, session: Session) -> str | None:
        run = await self._runs.get(run_id)
        if run is None:
            raise RuntimeError("An executing run must still exist.")
        if run.status != "running":
            return None
        try:
            return await self._agent.infer(
                InferenceRequest(
                    run.id,
                    run.session_id,
                    run.initial_instruction.prompt,
                    tuple(repo.slug for repo in session.environment.repositories),
                    await self._context.build(
                        run.session_id,
                        run.id,
                        instruction=run.initial_instruction.prompt,
                    ),
                )
            )
        finally:
            await complete_before_cancellation(self._stop_tools(run_id))

    def _outcome(
        self, run_id: RunId, task: asyncio.Task[str | None]
    ) -> tuple[ExecutionResult, str]:
        try:
            output = task.result()
        except asyncio.CancelledError:
            return "interrupted", "Execution was interrupted."
        except Exception as error:
            _logger.exception("Run %s failed", run_id.value)
            return "failed", str(error)
        if output is None:
            return "interrupted", "Stopped before execution."
        return "completed", output

    async def _finish(self, run_id: RunId, result: ExecutionResult, text: str) -> Run:
        async with (
            self._after_stopping_tools(run_id),
            self._transaction_scope(),
        ):
            run = await self._runs.get(run_id)
            if run is None:
                raise RuntimeError("An executing run must still exist.")
            if run.status in {
                "stopped",
                "cancelled",
                "completed",
                "failed",
                "interrupted",
            }:
                if run.needs_summary:
                    await self._queue.enqueue_next(
                        run.session_id, RunSummarization(run.id)
                    )
                return run
            session = await self._sessions.get(run.session_id)
            if session is None:
                raise RuntimeError("An executing run must have a session.")
            finished = run.finish(result, text)
            await self._runs.save(finished)
            await self._sessions.save(session.release_workspace(run_id))
            await self._queue.enqueue_next(run.session_id, RunSummarization(run.id))
            return finished

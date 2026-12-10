import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    AsyncExitStack,
    asynccontextmanager,
)

from ....domain.exceptions import ConflictError
from ....domain.run import (
    ExecutionResult,
    OutputId,
    Run,
    RunId,
    RunRepository,
    RunStatus,
)
from ....domain.session import Session, SessionId, SessionRepository
from ....domain.session_job import RunSummarization
from ... import HistoryRecorder, TransactionRunner, complete_before_cancellation
from ...exceptions import NotFoundError, RunRecoveryRequiredError
from ...session_job import SessionJobQueue
from .._agent import CodingAgent, CodingAgentRequest, CodingAgentResult
from .._context_service import ContextService
from .._history import record_status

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
        queue: SessionJobQueue,
        context: ContextService,
        history: HistoryRecorder,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._history = history
        self._transactions = transactions
        self._agent = agent
        self._workspace = open_workspace
        self._workspace_opening = workspace_opening
        self._queue = queue
        self._context = context

    async def execute(
        self,
        session_id: SessionId,
        run_id: RunId,
        *,
        on_started: Callable[[], None] | None = None,
    ) -> RunStatus:
        run, session, interrupted = await self._reserve_workspace(session_id, run_id)
        if session is None:
            return run.status

        result: ExecutionResult = "interrupted"
        output = _INTERRUPTED_TEXT
        final_output_ids: tuple[OutputId, ...] | None = None
        if not interrupted:
            try:
                if on_started is not None:
                    on_started()
                context = await self._context.build(
                    session_id, run_id, instruction=run.initial_instruction.prompt
                )
                async with self._open_workspace(run, session):
                    answer = await self._run_agent(run, session, context)
                output = answer.text
                final_output_ids = answer.output_ids
                result = "completed"
            except asyncio.CancelledError:
                result, output = "interrupted", _INTERRUPTED_TEXT
            except RunRecoveryRequiredError:
                # Keep durable state available for interrupted-run recovery.
                raise
            except Exception as error:
                _logger.exception("Run %s failed", run_id.value)
                result, output = "failed", str(error)

        async def record_outcome() -> RunStatus:
            current = await self._runs.get(run_id)
            if current is None:
                raise NotFoundError("Run not found.")
            if current.terminal:
                return current.status
            workspace_session = await self._sessions.get(session_id)
            if workspace_session is None:
                raise NotFoundError("Session not found.")

            references = final_output_ids
            if (
                result == "completed"
                and not current.stop_requested
                and not references
                and output
            ):
                # A non-streamed result still belongs to history, not the status event.
                identifier = OutputId(f"{run_id.value}:result")
                await self._history.record(run_id, "text", output, output_id=identifier)
                references = (identifier,)
            finished = current.finish(result, output, references)
            await self._runs.save(finished)
            await record_status(self._history, finished)
            await self._sessions.save(workspace_session.release_workspace(run_id))
            await self._queue.enqueue_next(session_id, RunSummarization(run_id))
            return finished.status

        return await self._persist_outcome(run_id, record_outcome)

    async def _reserve_workspace(
        self, session_id: SessionId, run_id: RunId
    ) -> tuple[Run, Session | None, bool]:
        async def reserve() -> tuple[Run, Session | None]:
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
            await record_status(self._history, running)
            await self._sessions.save(reserved)
            return running, reserved

        reservation: tuple[Run, Session | None] | None = None

        async def commit() -> None:
            nonlocal reservation
            reservation = await self._transactions.run(reserve)

        # Keep the committed reservation available to execute even on cancellation.
        interrupted = False
        try:
            await complete_before_cancellation(commit())
        except asyncio.CancelledError:
            if reservation is None or reservation[1] is None:
                raise
            interrupted = True
        assert reservation is not None
        return *reservation, interrupted

    @asynccontextmanager
    async def _open_workspace(self, run: Run, session: Session) -> AsyncGenerator[None]:
        stack = AsyncExitStack()
        try:
            with self._workspace_opening(session.id, run.id):
                await stack.enter_async_context(self._workspace(run.id, session))
            yield
        finally:
            await complete_before_cancellation(stack.aclose())

    async def _run_agent(
        self, run: Run, session: Session, context: str
    ) -> CodingAgentResult:
        current = await self._runs.get(run.id)
        if current is None:
            raise NotFoundError("Run not found.")
        if current.stop_requested:
            raise asyncio.CancelledError
        return await self._agent.run(
            CodingAgentRequest(
                run.id,
                run.session_id,
                run.initial_instruction.prompt,
                tuple(repo.slug for repo in session.environment.repositories),
                context,
            )
        )

    async def _persist_outcome(
        self, run_id: RunId, operation: Callable[[], Awaitable[RunStatus]]
    ) -> RunStatus:
        try:
            return await complete_before_cancellation(self._transactions.run(operation))
        except asyncio.CancelledError:
            # The transaction may have committed before cancellation was delivered.
            run = await self._runs.get(run_id)
            if run is not None and run.terminal:
                return run.status
            raise

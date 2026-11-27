import asyncio
import logging

from ....domain.session import (
    ExecutionResult,
    Instruction,
    InstructionId,
    Run,
    RunRepository,
    SessionRepository,
)
from ... import TransactionScope
from .._active_runs import ActiveRunTasks
from .._activity import RunEvent
from .._activity_log import RunActivityLog
from .._load import load_run, load_session
from .._ports import CodingAgent, FollowUpInbox

_logger = logging.getLogger(__name__)


class ExecuteNextRun:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        activity: RunActivityLog,
        agent: CodingAgent,
        active_runs: ActiveRunTasks,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._activity = activity
        self._agent = agent
        self._active_runs = active_runs
        self._transaction_scope = transaction_scope

    async def execute(self) -> bool:
        async with self._transaction_scope():
            queued = await self._runs.next_queued()
            if queued is None:
                return False
            current_session = await load_session(self._sessions, queued.session_id)
            run = queued.start()
            session = current_session.reserve_workspace(run.id)
            await self._sessions.save(session)
            await self._runs.save(run)
            await self._activity.append(RunEvent(run.id, "started", "Agent started."))

        async def record(event: RunEvent) -> None:
            async with self._transaction_scope():
                await self._activity.append(event)

        async def pending() -> list[Instruction]:
            return (await load_run(self._runs, run.id)).pending_instructions()

        async def delivered(instruction_id: InstructionId) -> None:
            async with self._transaction_scope():
                current = await load_run(self._runs, run.id)
                updated = current.record_delivery(instruction_id)
                if updated is not current:
                    await self._runs.save(updated)
                    await self._activity.append(
                        RunEvent(
                            run.id, "follow_up_delivered", detail=instruction_id.value
                        )
                    )

        async def process() -> str:
            # A stop may have committed before the child was registered.
            if (await load_run(self._runs, run.id)).stop_requested:
                raise asyncio.CancelledError
            return await self._agent.run(
                session,
                run,
                await self._runs.previous(run),
                record,
                FollowUpInbox(pending, delivered),
            )

        try:
            result = await self._active_runs.execute(run.id, process)
        except asyncio.CancelledError:
            await self._finish(run, "interrupted", "The worker was interrupted.")
            worker = asyncio.current_task()
            if worker is not None and worker.cancelling():
                raise
        except Exception as error:
            _logger.exception("Run %s failed", run.id.value)
            await self._finish(run, "failed", str(error))
        else:
            await self._finish(run, "completed", result)
        return True

    async def _finish(self, run: Run, result: ExecutionResult, text: str) -> None:
        async with self._transaction_scope():
            current = await load_run(self._runs, run.id)
            session = await load_session(self._sessions, current.session_id)
            settled = current.finish(result)
            await self._runs.save(settled)
            await self._sessions.save(session.release_workspace(settled.id))
            if settled.status == "stopped":
                text = "Run stopped. Workspace changes were kept."
            await self._activity.append(RunEvent(settled.id, settled.status, text))

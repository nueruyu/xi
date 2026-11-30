from ....domain.run import ExecutionResult, RunId, RunRepository
from ....domain.session import SessionRepository
from ... import TransactionScope
from .._run_tool_cleanup import RunToolCleanup


class FinishRun:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
        cleanup: RunToolCleanup,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._cleanup = cleanup
        self._transaction_scope = transaction_scope

    async def execute(self, run_id: RunId, result: ExecutionResult, text: str) -> None:
        async with (
            self._cleanup.after_stopping_tools(run_id),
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
                return
            session = await self._sessions.get(run.session_id)
            if session is None:
                raise RuntimeError("An executing run must have a session.")
            await self._runs.save(run.finish(result, text))
            await self._sessions.save(session.release_workspace(run.id))

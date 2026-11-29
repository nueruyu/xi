from ....domain.run import ExecutionResult, RunId, RunRepository
from ....domain.session import SessionRepository
from ... import TransactionScope
from .._observations import RecordObservation
from .._tool_lifecycle import record_settlements


class FinishRun:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
        record: RecordObservation,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._record = record
        self._transaction_scope = transaction_scope

    async def execute(self, run_id: RunId, result: ExecutionResult, text: str) -> None:
        async with self._transaction_scope():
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
            closure = run.close(result, text)
            await record_settlements(self._record, closure.settlements)
            await self._runs.save(closure.run, previous=run)
            await self._sessions.save(session.release_workspace(run.id))

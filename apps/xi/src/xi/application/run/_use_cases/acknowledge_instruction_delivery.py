from ....domain.run import InstructionId, RunId, RunRepository
from ....domain.session import SessionRepository
from ... import HistoryRecorder, TransactionScope
from .._history import record_follow_up
from .._session_activity import record_run_activity


class AcknowledgeInstructionDelivery:
    def __init__(
        self,
        runs: RunRepository,
        transaction_scope: TransactionScope,
        sessions: SessionRepository,
        history: HistoryRecorder,
    ) -> None:
        self._runs = runs
        self._history = history
        self._sessions = sessions
        self._transaction_scope = transaction_scope

    async def execute(self, run_id: RunId, instruction_id: InstructionId) -> None:
        async with self._transaction_scope():
            run = await self._runs.get(run_id)
            if run is None:
                raise RuntimeError("An executing run must still exist.")
            delivered = run.record_delivery(instruction_id)
            if delivered is not run:
                await self._runs.save(delivered)
                await record_follow_up(
                    self._history, run.id, instruction_id, delivered=True
                )
                await record_run_activity(self._sessions, run.id)

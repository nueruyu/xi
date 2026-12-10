from ...domain.run import RunId
from ...domain.session import SessionRepository
from .. import TransactionScope
from ._observations import ExecutionObservation, RecordObservation, RunObservation
from ._session_activity import record_run_activity


class RunObservationService:
    def __init__(
        self,
        record: RecordObservation,
        transaction_scope: TransactionScope,
        sessions: SessionRepository,
    ) -> None:
        self._record = record
        self._transaction_scope = transaction_scope
        self._sessions = sessions

    async def record(self, run_id: RunId, observation: ExecutionObservation) -> None:
        async with self._transaction_scope():
            await self.record_in_transaction(RunObservation(run_id, observation))

    async def record_in_transaction(self, observation: RunObservation) -> None:
        await self._record(observation)
        if observation.records_session_activity:
            await record_run_activity(self._sessions, observation.run_id)

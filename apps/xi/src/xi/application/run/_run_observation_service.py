from ...domain.run import RunId
from .. import TransactionScope
from ._observations import ExecutionObservation, RecordObservation, RunObservation


class RunObservationService:
    def __init__(
        self, record: RecordObservation, transaction_scope: TransactionScope
    ) -> None:
        self._record = record
        self._transaction_scope = transaction_scope

    async def record(self, run_id: RunId, observation: ExecutionObservation) -> None:
        async with self._transaction_scope():
            await self._record(RunObservation(run_id, observation))

from ....domain.run import RunId
from ... import TransactionScope
from .._observations import ExecutionObservation, RecordObservation, RunObservation


class RecordRunObservation:
    def __init__(
        self, record: RecordObservation, transaction_scope: TransactionScope
    ) -> None:
        self._record = record
        self._transaction_scope = transaction_scope

    async def execute(self, run_id: RunId, observation: ExecutionObservation) -> None:
        async with self._transaction_scope():
            await self._record(RunObservation(run_id, observation))

from ....domain.run import InstructionId, RunId, RunRepository
from ... import TransactionScope


class AcknowledgeInstructionDelivery:
    def __init__(
        self, runs: RunRepository, transaction_scope: TransactionScope
    ) -> None:
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(self, run_id: RunId, instruction_id: InstructionId) -> None:
        async with self._transaction_scope():
            run = await self._runs.get(run_id)
            if run is None:
                raise RuntimeError("An executing run must still exist.")
            delivered = run.record_delivery(instruction_id)
            if delivered is not run:
                await self._runs.save(delivered, previous=run)

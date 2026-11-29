import json
from collections.abc import Collection

from ...domain.run import (
    Run,
    RunId,
    RunRepository,
    ToolAccess,
    ToolExecutionId,
    ToolExecutionOutcome,
    ToolSettlement,
)
from .. import TransactionScope
from ..exceptions import NotFoundError
from ._observations import (
    RecordObservation,
    RunObservation,
    ToolCall,
    ToolError,
    ToolOutput,
    ToolProgress,
)


async def record_settlements(
    record: RecordObservation, settlements: tuple[ToolSettlement, ...]
) -> None:
    for settlement in settlements:
        tool = settlement.execution
        terminal = ToolOutput if tool.state == "completed" else ToolError
        await record(
            RunObservation(
                tool.id.run_id, terminal(tool.name, settlement.detail, tool.id.call_id)
            )
        )


class RunToolLifecycle:
    """Commit a run's decisions and the corresponding timeline facts together."""

    def __init__(
        self,
        runs: RunRepository,
        transaction: TransactionScope,
        record: RecordObservation,
    ) -> None:
        self._runs = runs
        self._transaction = transaction
        self._record = record

    async def read(self, id: RunId) -> Run:
        run = await self._runs.get(id)
        if run is None:
            raise NotFoundError("Run not found.")
        return run

    async def accept(
        self, id: ToolExecutionId, name: str, arguments: str, access: ToolAccess
    ) -> None:
        async with self._transaction():
            run = await self.read(id.run_id)
            updated = run.accept_tool(id.call_id, name, access)
            await self._runs.save(updated, previous=run)
            await self._record(
                RunObservation(run.id, ToolCall(name, arguments, id.call_id))
            )

    async def admit(self, id: ToolExecutionId) -> ToolExecutionId | None:
        async with self._transaction():
            run = await self.read(id.run_id)
            updated, blocker = run.admit_tool(id)
            if blocker is None:
                await self._runs.save(updated, previous=run)
            return blocker

    async def progress(self, id: ToolExecutionId, preview: dict[str, str]) -> None:
        async with self._transaction():
            run = await self.read(id.run_id)
            updated = run.report_tool_progress(id, preview)
            tool = updated.tool(id)
            await self._runs.save(updated, previous=run)
            await self._record(
                RunObservation(
                    run.id,
                    ToolProgress(
                        tool.name,
                        id.call_id,
                        json.dumps(tool.preview, ensure_ascii=False),
                    ),
                )
            )

    async def settle(
        self, id: ToolExecutionId, outcome: ToolExecutionOutcome, detail: str
    ) -> None:
        async with self._transaction():
            run = await self.read(id.run_id)
            updated, fact = run.settle_tool(id, outcome, detail)
            await self._runs.save(updated, previous=run)
            await record_settlements(self._record, (fact,))

    async def record_cancellations(
        self, id: RunId, cancelled: Collection[ToolExecutionId]
    ) -> None:
        if not cancelled:
            return
        async with self._transaction():
            run = await self.read(id)
            updated, facts = run.abandon_tools("cancelled", cancelled)
            if facts:
                await self._runs.save(updated, previous=run)
                await record_settlements(self._record, facts)

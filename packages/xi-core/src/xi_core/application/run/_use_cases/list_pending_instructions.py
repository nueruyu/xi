from ....domain.run import Instruction, RunId
from .._query_service import RunQueryService


class ListPendingInstructions:
    def __init__(self, queries: RunQueryService) -> None:
        self._queries = queries

    async def execute(self, run_id: RunId) -> list[Instruction]:
        pending = await self._queries.pending_instructions(run_id)
        if pending is None:
            raise RuntimeError("An executing run must still exist.")
        return pending

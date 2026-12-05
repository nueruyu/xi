from ....domain.run import RunId, RunRepository
from ....domain.tool_execution import ToolExecutionId
from .._output_store import (
    MAX_OUTPUT_SEARCH_BYTES,
    OutputStream,
    ToolOutputStore,
)


class SearchToolOutput:
    def __init__(self, store: ToolOutputStore, runs: RunRepository) -> None:
        self._store = store
        self._runs = runs

    async def execute(
        self,
        run_id: RunId,
        execution_id: str,
        stream: OutputStream,
        query: str,
        offset: int = 0,
    ) -> list[int]:
        pattern = query.encode("utf-8")
        if offset < 0 or not 0 < len(pattern) <= MAX_OUTPUT_SEARCH_BYTES:
            raise ValueError("Invalid output search query or offset.")
        run = await self._runs.get(run_id)
        if run is None:
            raise ValueError("Run not found.")
        return await self._store.search(
            run.session_id, ToolExecutionId(execution_id), stream, pattern, offset
        )

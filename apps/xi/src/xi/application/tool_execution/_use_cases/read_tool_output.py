from ....domain.run import RunId, RunRepository
from ....domain.tool_execution import ToolExecutionId
from .._output_store import (
    MAX_OUTPUT_READ_BYTES,
    OutputPage,
    OutputStream,
    ToolOutputStore,
)


class ReadToolOutput:
    def __init__(self, store: ToolOutputStore, runs: RunRepository) -> None:
        self._store = store
        self._runs = runs

    async def execute(
        self,
        run_id: RunId,
        execution_id: str,
        stream: OutputStream,
        offset: int,
        limit: int,
        *,
        tail: bool = False,
    ) -> OutputPage:
        if offset < 0 or not 0 < limit <= MAX_OUTPUT_READ_BYTES:
            raise ValueError(f"Read up to {MAX_OUTPUT_READ_BYTES} bytes at a time.")
        run = await self._runs.get(run_id)
        if run is None:
            raise ValueError("Run not found.")
        return await self._store.read(
            run.session_id,
            ToolExecutionId(execution_id),
            stream,
            offset,
            limit,
            tail=tail,
        )

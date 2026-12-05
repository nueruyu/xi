from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from ...domain.exceptions import ConflictError
from ...domain.run import RunId, RunRepository
from ...domain.tool_execution import ToolExecutionId
from ..run import RunQueryService
from ._output_store import ToolOutputCapture, ToolOutputStore


class CaptureToolOutput:
    def __init__(
        self, store: ToolOutputStore, runs: RunRepository, queries: RunQueryService
    ) -> None:
        self._store = store
        self._runs = runs
        self._queries = queries

    @asynccontextmanager
    async def capture(
        self, run_id: RunId, call_id: str
    ) -> AsyncGenerator[tuple[ToolExecutionId, ToolOutputCapture]]:
        run = await self._runs.get(run_id)
        calls = await self._queries.tool_calls(run_id, call_id=call_id)
        if run is None or not calls:
            raise ConflictError("Unknown tool call in this run.")
        execution_id = calls[-1].execution_id
        async with self._store.capture(run.session_id, execution_id) as capture:
            yield execution_id, capture

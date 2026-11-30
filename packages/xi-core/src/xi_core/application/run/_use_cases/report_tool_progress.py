from ....domain.exceptions import ConflictError
from ....domain.run import RunId
from ....domain.tool_execution import ProcessOutput
from .._query_service import RunQueryService
from .._tool_execution_recorder import ToolExecutionRecorder


class ReportToolProgress:
    def __init__(
        self, queries: RunQueryService, recorder: ToolExecutionRecorder
    ) -> None:
        self._queries = queries
        self._recorder = recorder

    async def execute(
        self, run_id: RunId, call_id: str, preview: ProcessOutput
    ) -> None:
        calls = await self._queries.tool_calls(run_id, call_id=call_id)
        if not calls:
            raise ConflictError("Unknown tool call ID in this run.")
        await self._recorder.progress(run_id, calls[0], preview)

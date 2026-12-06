from ....domain.exceptions import ConflictError
from ....domain.run import RunId
from ....domain.tool_execution import ProcessOutput
from .._tool_execution_recorder import ToolExecutionRecorder
from .._tool_execution_runtime import ToolExecutionRuntime


class ReportToolProgress:
    def __init__(
        self, runtime: ToolExecutionRuntime, recorder: ToolExecutionRecorder
    ) -> None:
        self._runtime = runtime
        self._recorder = recorder

    async def execute(
        self, run_id: RunId, call_id: str, preview: ProcessOutput
    ) -> None:
        for call in self._runtime.calls(run_id):
            if call.call_id == call_id:
                await self._recorder.progress(run_id, call, preview)
                return
        raise ConflictError("Unknown tool call ID in this run.")

from ...domain.run import RunId
from ...domain.tool_execution import ToolExecution, ToolExecutionRepository
from ._tool_execution_runtime import ToolExecutionRuntime


def live_run_executions(
    run_id: RunId, runtime: ToolExecutionRuntime, repository: ToolExecutionRepository
) -> list[ToolExecution]:
    return [
        tool
        for call in runtime.calls(run_id)
        if (tool := repository.get(call.execution_id)) is not None
    ]

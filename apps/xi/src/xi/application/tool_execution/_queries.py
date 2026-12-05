from ...domain.run import RunId
from ...domain.tool_execution import ToolExecution, ToolExecutionRepository
from ..run import RunQueryService


async def live_run_executions(
    run_id: RunId, queries: RunQueryService, repository: ToolExecutionRepository
) -> list[ToolExecution]:
    calls = await queries.tool_calls(run_id)
    return [
        tool
        for call in calls
        if (tool := repository.get(call.execution_id)) is not None
    ]

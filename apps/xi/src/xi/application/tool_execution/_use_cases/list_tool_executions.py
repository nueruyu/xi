from ....domain.run import RunId
from ....domain.tool_execution import ToolExecution, ToolExecutionRepository
from .._queries import live_run_executions
from .._tool_execution_runtime import ToolExecutionRuntime


class ListToolExecutions:
    def __init__(
        self, runtime: ToolExecutionRuntime, repository: ToolExecutionRepository
    ) -> None:
        self._runtime = runtime
        self._repository = repository

    async def execute(self, run_id: RunId) -> list[ToolExecution]:
        return live_run_executions(run_id, self._runtime, self._repository)

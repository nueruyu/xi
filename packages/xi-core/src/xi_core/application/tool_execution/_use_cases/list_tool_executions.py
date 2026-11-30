from ....domain.run import RunId
from ....domain.tool_execution import (
    ToolExecution,
    ToolExecutionRepository,
)
from ...run import RunQueryService
from .._queries import live_run_executions


class ListToolExecutions:
    def __init__(
        self, queries: RunQueryService, repository: ToolExecutionRepository
    ) -> None:
        self._queries = queries
        self._repository = repository

    async def execute(self, run_id: RunId) -> list[ToolExecution]:
        return await live_run_executions(run_id, self._queries, self._repository)

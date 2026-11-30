from ...domain.tool_execution import (
    ToolExecution,
    ToolExecutionId,
    ToolExecutionRepository,
)


class InMemoryToolExecutionRepository(ToolExecutionRepository):
    def __init__(self) -> None:
        self._executions: dict[ToolExecutionId, ToolExecution] = {}

    def get(self, id: ToolExecutionId) -> ToolExecution | None:
        return self._executions.get(id)

    def save(self, execution: ToolExecution) -> None:
        self._executions[execution.id] = execution

    def remove(self, id: ToolExecutionId) -> None:
        self._executions.pop(id, None)

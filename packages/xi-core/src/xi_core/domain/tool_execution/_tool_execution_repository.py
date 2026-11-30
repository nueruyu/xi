from abc import ABC, abstractmethod

from ..exceptions import ConflictError
from ._tool_execution import ToolExecution, ToolExecutionId


class ToolExecutionRepository(ABC):
    @abstractmethod
    def get(self, id: ToolExecutionId) -> ToolExecution | None: ...

    def require(self, id: ToolExecutionId) -> ToolExecution:
        execution = self.get(id)
        if execution is None:
            raise ConflictError("Unknown tool execution ID.")
        return execution

    @abstractmethod
    def save(self, execution: ToolExecution) -> None: ...

    @abstractmethod
    def remove(self, id: ToolExecutionId) -> None: ...

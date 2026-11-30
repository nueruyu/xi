from abc import ABC, abstractmethod

from ._tool_execution import ToolExecution, ToolExecutionId


class ToolExecutionRepository(ABC):
    @abstractmethod
    def get(self, id: ToolExecutionId) -> ToolExecution | None: ...

    @abstractmethod
    def save(self, execution: ToolExecution) -> None: ...

    @abstractmethod
    def remove(self, id: ToolExecutionId) -> None: ...

from abc import ABC, abstractmethod

from .._ids import RunId
from ._tool_execution import ToolExecution


class ToolExecutionRepository(ABC):
    @abstractmethod
    async def add(self, execution: ToolExecution) -> None: ...

    @abstractmethod
    async def get(self, run_id: RunId, call_id: str) -> ToolExecution | None: ...

    @abstractmethod
    async def save(self, execution: ToolExecution) -> None: ...

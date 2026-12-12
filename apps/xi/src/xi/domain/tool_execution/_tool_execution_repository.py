from abc import ABC, abstractmethod

from .._ids import RunId, SessionId
from ._tool_execution import ToolExecution, ToolExecutionId


class ToolExecutionRepository(ABC):
    @abstractmethod
    async def add(self, execution: ToolExecution) -> None: ...

    @abstractmethod
    async def get(self, run_id: RunId, call_id: str) -> ToolExecution | None: ...

    @abstractmethod
    async def get_in_session(
        self, session_id: SessionId, execution_id: ToolExecutionId
    ) -> ToolExecution | None: ...

    @abstractmethod
    async def save(self, execution: ToolExecution) -> None: ...

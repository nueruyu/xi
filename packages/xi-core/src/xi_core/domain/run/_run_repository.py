from abc import ABC, abstractmethod

from .._ids import RunId, SessionId
from ._run import Run
from ._tool_execution import ToolExecution, ToolExecutionId


class RunRepository(ABC):
    @abstractmethod
    async def add(self, run: Run) -> None: ...
    @abstractmethod
    async def save(self, run: Run) -> None: ...
    @abstractmethod
    async def get(self, run_id: RunId) -> Run | None: ...
    @abstractmethod
    async def get_in_session(
        self, session_id: SessionId, run_id: RunId
    ) -> Run | None: ...
    @abstractmethod
    async def get_tool(self, id: ToolExecutionId) -> ToolExecution: ...
    @abstractmethod
    async def save_tool_progress(
        self, id: ToolExecutionId, preview: dict[str, str]
    ) -> None:
        """Update only a running tool. A settlement permanently closes progress."""
        ...

    @abstractmethod
    async def has_queued(self, session_id: SessionId) -> bool: ...
    @abstractmethod
    async def next_queued(self) -> Run | None: ...
    @abstractmethod
    async def previous(self, run: Run) -> list[RunId]: ...
    @abstractmethod
    async def executing(self) -> list[RunId]: ...

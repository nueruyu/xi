from abc import ABC, abstractmethod
from collections.abc import Collection

from ...domain.run import RunId
from ...domain.session import SessionId
from ...domain.tool_execution import ToolCallReference, ToolExecutionId
from ._view import RunView, SessionRunPage


class RunQueryService(ABC):
    @abstractmethod
    async def is_running(self, run_id: RunId) -> bool: ...

    @abstractmethod
    async def tool_calls(
        self,
        run_id: RunId,
        execution_ids: Collection[ToolExecutionId] | None = None,
        call_id: str | None = None,
    ) -> list[ToolCallReference]: ...

    @abstractmethod
    async def unfinished_tool_calls(self, run_id: RunId) -> list[ToolCallReference]: ...

    @abstractmethod
    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None: ...

    @abstractmethod
    async def runs(
        self, session_id: SessionId, after: int | None = None
    ) -> SessionRunPage | None: ...

from abc import ABC, abstractmethod
from collections.abc import Collection

from ...domain.run import RunId
from ...domain.session import SessionId
from ...domain.tool_execution import ToolExecutionId
from ._observations import RecordedToolCall
from ._view import RunContextSource, RunView, SessionRunPage


class RunQueryService(ABC):
    @abstractmethod
    async def is_running(self, run_id: RunId) -> bool: ...

    @abstractmethod
    async def tool_calls(
        self,
        run_id: RunId,
        execution_ids: Collection[ToolExecutionId] | None = None,
        call_id: str | None = None,
    ) -> list[RecordedToolCall]: ...

    @abstractmethod
    async def unfinished_tool_calls(self, run_id: RunId) -> list[RecordedToolCall]: ...

    @abstractmethod
    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None: ...

    @abstractmethod
    async def previous_context(
        self, session_id: SessionId, run_id: RunId
    ) -> tuple[RunContextSource, ...]: ...

    @abstractmethod
    async def runs(
        self, session_id: SessionId, after: int | None = None
    ) -> SessionRunPage | None: ...

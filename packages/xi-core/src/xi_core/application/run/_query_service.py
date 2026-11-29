from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Sequence

from ...domain.run import Instruction, RunId
from ...domain.session import SessionId
from ._view import RunView, SessionRunPage, ToolExecutionView

ReadToolExecutions = Callable[
    [RunId, Sequence[str] | None], Awaitable[list[ToolExecutionView]]
]


class RunQueryService(ABC):
    @abstractmethod
    async def tool_executions(
        self, run_id: RunId, call_ids: Sequence[str] | None
    ) -> list[ToolExecutionView]:
        """Return matching executions in submission order. Omitted IDs select pending work."""
        ...

    @abstractmethod
    async def pending_instructions(self, run_id: RunId) -> list[Instruction] | None: ...

    @abstractmethod
    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None: ...

    @abstractmethod
    async def runs(
        self, session_id: SessionId, after: int | None = None
    ) -> SessionRunPage | None: ...

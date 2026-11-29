from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Sequence

from ...domain.run import RunId
from ...domain.session import SessionId
from ._view import RunView, SessionRunPage, ToolExecutionView

ReadToolExecutions = Callable[
    [RunId, Sequence[str] | None], Awaitable[list[ToolExecutionView]]
]


class RunQueryService(ABC):
    @abstractmethod
    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None: ...

    @abstractmethod
    async def runs(
        self, session_id: SessionId, after: int | None = None
    ) -> SessionRunPage | None: ...

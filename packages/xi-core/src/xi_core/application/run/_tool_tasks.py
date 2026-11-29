from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Collection, Coroutine

from ...domain.run import ToolExecutionId, ToolExecutionOutcome


class ToolTasks(ABC):
    """Async work owned by one run. Settlement includes cancellation before dispatch."""

    @abstractmethod
    def submit(
        self,
        id: ToolExecutionId,
        work: Callable[[], Coroutine[None, None, object]],
        settled: Callable[[ToolExecutionOutcome], None],
    ) -> Awaitable[object]: ...

    @abstractmethod
    async def wait_first(
        self, ids: Collection[ToolExecutionId], timeout: float | None
    ) -> None: ...

    @abstractmethod
    async def cancel_all(self) -> None: ...

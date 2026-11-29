from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Collection, Coroutine

from ...domain.run import ToolExecutionId


class ToolTasks(ABC):
    """Live task handles for one run."""

    @abstractmethod
    def submit(
        self,
        id: ToolExecutionId,
        work: Callable[[], Coroutine[None, None, object]],
    ) -> Awaitable[object]: ...

    @abstractmethod
    async def wait_first(
        self, ids: Collection[ToolExecutionId], timeout: float | None
    ) -> bool:
        """Return whether any of the submitted tasks finished before the deadline."""
        ...

    @abstractmethod
    async def join_all(self) -> Collection[ToolExecutionId]: ...

    @abstractmethod
    async def cancel_all(self) -> Collection[ToolExecutionId]: ...

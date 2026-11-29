from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Iterable

from ...domain.run import ToolAccess, ToolExecution


class ToolExecutor(ABC):
    """Run-scoped capabilities supplied to the coding agent."""

    @abstractmethod
    async def submit(
        self,
        call_id: str,
        name: str,
        arguments: str,
        action: Callable[[], Awaitable[object]],
        *,
        access: ToolAccess = ToolAccess.INDEPENDENT,
        describe_result: Callable[[object], str] = str,
    ) -> ToolExecution:
        """Accept once and return the execution state after the initial wait."""
        ...

    @abstractmethod
    async def result(self, call_id: str) -> object:
        """Receive a live submission's value or error once, within this run scope.

        A cancelled waiter can retry. Process recovery restores status, not result delivery.
        The original tool exception or cancellation is raised to the recipient.
        """
        ...

    @abstractmethod
    async def wait(
        self, ids: Iterable[str] | None, timeout: float | None
    ) -> list[ToolExecution]:
        """Return snapshots after any selected tool finishes or the wait expires."""
        ...

    @abstractmethod
    async def report_progress(self, call_id: str, preview: dict[str, str]) -> None: ...

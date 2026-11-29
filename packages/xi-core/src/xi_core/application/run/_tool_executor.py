from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Iterable
from typing import TypeVar

from ._tool_catalog import ToolOperation
from ._view import ToolExecutionView, ToolOutputPreview

ToolResult = TypeVar("ToolResult")


class ToolExecutor(ABC):
    """Run-scoped capabilities supplied to the coding agent."""

    @abstractmethod
    async def submit(
        self,
        call_id: str,
        operation: ToolOperation,
        arguments: str,
        action: Callable[[], Awaitable[ToolResult]],
        *,
        describe_result: Callable[[ToolResult], str] = str,
    ) -> ToolExecutionView:
        """Accept a unique call ID and return its snapshot after up to ten seconds.

        The operation is the registration for the validated call being dispatched.
        Once scheduled, the action continues if the foreground wait is cancelled.
        A repeated ID or a closed run raises ConflictError.
        """
        ...

    @abstractmethod
    async def take_result(self, call_id: str) -> object:
        """Receive a live submission's value or error once, within this run scope.

        An unfinished submission is awaited. A cancelled waiter can retry.
        Process recovery restores execution status without restoring in-memory results.
        The original tool exception or cancellation is raised to the recipient.
        An unknown, already claimed or previously delivered ID raises ConflictError.
        """
        ...

    @abstractmethod
    async def wait_for_any(
        self, call_ids: Iterable[str] | None, timeout_seconds: float | None
    ) -> list[ToolExecutionView]:
        """Wait for any selected tool to finish, then return all selected snapshots.

        Omitted IDs select the currently pending calls in submission order. Explicit IDs
        keep first-occurrence order, including finished calls. Unknown IDs raise
        ConflictError. An empty selection returns immediately. Zero polls, None waits
        indefinitely, and a finite nonnegative timeout returns the latest snapshots.
        A timeout or cancelled waiter leaves the actions running.
        """
        ...

    @abstractmethod
    async def report_progress(
        self, call_id: str, preview: ToolOutputPreview
    ) -> None: ...

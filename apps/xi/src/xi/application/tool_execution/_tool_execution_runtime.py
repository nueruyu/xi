from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Collection
from contextlib import AbstractAsyncContextManager

from ...domain.run import RunId
from ...domain.tool_execution import (
    ToolCallReference,
    ToolConcurrency,
    ToolExecutionId,
)


class ToolExecutionRuntime(ABC):
    @abstractmethod
    def registration(
        self, run_id: RunId, call: ToolCallReference
    ) -> AbstractAsyncContextManager[None]: ...

    @abstractmethod
    def calls(self, run_id: RunId) -> tuple[ToolCallReference, ...]: ...

    @abstractmethod
    def workspace_access(
        self, run_id: RunId, concurrency: ToolConcurrency
    ) -> AbstractAsyncContextManager[None]: ...

    @abstractmethod
    def submit(
        self, execution_id: ToolExecutionId, work: Callable[[], Awaitable[object]]
    ) -> None: ...

    @abstractmethod
    async def take_result(self, execution_id: ToolExecutionId) -> object: ...

    @abstractmethod
    async def wait_first(
        self, execution_ids: Collection[ToolExecutionId], timeout: float | None
    ) -> None: ...

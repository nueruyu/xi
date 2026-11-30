from abc import ABC, abstractmethod
from collections.abc import Collection

from ...domain.run import RunId
from ...domain.session import SessionId
from ...domain.tool_execution import (
    ToolExecution,
    ToolExecutionId,
    ToolExecutionRepository,
)
from ._observations import RecordedToolCall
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
    ) -> list[RecordedToolCall]: ...

    @abstractmethod
    async def unfinished_tool_calls(self, run_id: RunId) -> list[RecordedToolCall]: ...

    @abstractmethod
    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None: ...

    @abstractmethod
    async def runs(
        self, session_id: SessionId, after: int | None = None
    ) -> SessionRunPage | None: ...


async def live_run_executions(
    run_id: RunId, queries: RunQueryService, repository: ToolExecutionRepository
) -> list[ToolExecution]:
    calls = await queries.tool_calls(run_id)
    return [
        tool
        for call in calls
        if (tool := repository.get(call.execution_id)) is not None
    ]

from contextvars import ContextVar
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ._execution_manager import ToolExecutionManager


class ToolExecutionContext:
    def __init__(self, execution_id: str, manager: "ToolExecutionManager") -> None:
        self._execution_id = execution_id
        self._manager = manager

    @property
    def execution_id(self) -> str:
        return self._execution_id

    async def report_progress(self, data: dict[str, object]) -> None:
        await self._manager.report_progress(self.execution_id, data)


current_execution: ContextVar[ToolExecutionContext] = ContextVar("tool_execution")


def current_tool_execution() -> ToolExecutionContext:
    """Access the current execution from inside a tool function."""
    return current_execution.get()

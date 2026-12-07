from collections.abc import Callable, Sequence
from typing import Any

from ..exceptions import ToolError
from ._execution import ToolExecution
from ._execution_manager import ToolExecutionManager

TOOL_EXECUTION_INSTRUCTIONS = (
    "A slow tool returns a receipt with an execution_id and status. "
    "Use get_tool_status or wait_tools to inspect that execution. "
    "Use list_tool_executions to see this run's work. "
    "Continue independent work while a tool runs. Its result arrives "
    "automatically for the original tool call. Do not restart pending work."
)


def execution_status(execution: ToolExecution) -> dict[str, object]:
    status: dict[str, object] = {
        "execution_id": execution.id,
        "tool": execution.name,
        "status": execution.state,
    }
    if execution.progress is not None:
        status["progress"] = execution.progress.copy()
    return status


class ToolExecutionControls:
    def __init__(self, executions: ToolExecutionManager) -> None:
        self._executions = executions

    def functions(self) -> Sequence[Callable[..., Any]]:
        return (self.get_tool_status, self.list_tool_executions, self.wait_tools)

    def _get(self, execution_id: str) -> ToolExecution:
        execution = self._executions.get(execution_id)
        if execution.control:
            raise ToolError("Unknown tool execution ID in this run.")
        return execution

    async def get_tool_status(self, execution_id: str) -> dict[str, object]:
        """Return the current status and available progress of one execution."""
        return execution_status(self._get(execution_id))

    async def list_tool_executions(self) -> list[dict[str, object]]:
        """List this run's work with IDs, statuses and available progress."""
        return [
            execution_status(execution)
            for execution in self._executions.list_executions()
        ]

    async def wait_tools(
        self,
        execution_ids: list[str] | None = None,
        timeout_seconds: float | None = None,
    ) -> list[dict[str, object]]:
        """Wait for any selected execution; zero checks immediately."""
        ids = (
            list(dict.fromkeys(execution_ids))
            if execution_ids is not None
            else [e.id for e in self._executions.list_executions() if e.pending]
        )
        for id in ids:
            self._get(id)
        await self._executions.wait_first(ids, timeout_seconds)
        return [execution_status(self._get(id)) for id in ids]

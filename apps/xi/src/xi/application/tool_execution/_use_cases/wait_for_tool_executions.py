import math
from collections.abc import Iterable

from ....domain.exceptions import ConflictError
from ....domain.run import RunId
from ....domain.tool_execution import (
    ToolExecution,
    ToolExecutionId,
    ToolExecutionRepository,
)
from .._queries import live_run_executions
from .._tool_execution_runtime import ToolExecutionRuntime


class WaitForToolExecutions:
    def __init__(
        self,
        runtime: ToolExecutionRuntime,
        repository: ToolExecutionRepository,
    ) -> None:
        self._runtime = runtime
        self._repository = repository

    async def execute(
        self,
        run_id: RunId,
        execution_ids: Iterable[str] | None,
        timeout_seconds: float | None,
    ) -> list[ToolExecution]:
        if timeout_seconds is not None and (
            not math.isfinite(timeout_seconds) or timeout_seconds < 0
        ):
            raise ValueError("Wait timeout must be finite and nonnegative.")
        if execution_ids is None:
            ids = [
                tool.id
                for tool in live_run_executions(
                    run_id, self._runtime, self._repository
                )
                if tool.pending
            ]
        else:
            ids = list(dict.fromkeys(ToolExecutionId(value) for value in execution_ids))
            owned = {call.execution_id for call in self._runtime.calls(run_id)}
            if not owned.issuperset(ids):
                raise ConflictError("Unknown tool execution ID in this run.")
        selected = [self._repository.require(id) for id in ids]
        if selected and timeout_seconds != 0 and all(tool.pending for tool in selected):
            await self._runtime.wait_first(ids, timeout_seconds)
        return [self._repository.require(id) for id in ids]

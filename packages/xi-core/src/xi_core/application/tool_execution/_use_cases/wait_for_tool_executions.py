import math
from collections.abc import Iterable

from ....domain.exceptions import ConflictError
from ....domain.run import RunId
from ....domain.tool_execution import (
    ToolExecution,
    ToolExecutionId,
    ToolExecutionRepository,
)
from ...run import RunQueryService
from .._queries import live_run_executions
from .._tool_task_service import ToolTaskService


class WaitForToolExecutions:
    def __init__(
        self,
        queries: RunQueryService,
        repository: ToolExecutionRepository,
        tasks: ToolTaskService,
    ) -> None:
        self._queries = queries
        self._repository = repository
        self._tasks = tasks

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
                for tool in await live_run_executions(
                    run_id, self._queries, self._repository
                )
                if tool.pending
            ]
        else:
            ids = list(dict.fromkeys(ToolExecutionId(value) for value in execution_ids))
            calls = await self._queries.tool_calls(run_id, execution_ids=ids)
            if len(calls) != len(ids):
                raise ConflictError("Unknown tool execution ID in this run.")
        selected = [self._repository.require(id) for id in ids]
        if selected and timeout_seconds != 0 and all(tool.pending for tool in selected):
            await self._tasks.wait_first(ids, timeout_seconds)
        return [self._repository.require(id) for id in ids]

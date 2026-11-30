from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from ...domain.run import RunId
from ...domain.tool_execution import ToolExecutionRepository
from ._query_service import RunQueryService
from ._tool_execution_recorder import ToolExecutionRecorder
from ._tool_task_service import ToolTaskService


class RunToolCleanup:
    def __init__(
        self,
        queries: RunQueryService,
        repository: ToolExecutionRepository,
        tasks: ToolTaskService,
        recorder: ToolExecutionRecorder,
    ) -> None:
        self._queries = queries
        self._repository = repository
        self._tasks = tasks
        self._recorder = recorder

    async def stop(self, run_id: RunId) -> None:
        async with self._tasks.registration(run_id):
            await self._stop(run_id)

    @asynccontextmanager
    async def after_stopping_tools(self, run_id: RunId) -> AsyncGenerator[None]:
        """Drain calls and serialize the workspace release with concurrent launches."""
        async with self._tasks.registration(run_id):
            await self._stop(run_id)
            yield

    async def _stop(self, run_id: RunId) -> None:
        calls = await self._queries.tool_calls(run_id)
        ids = [call.execution_id for call in calls]
        cancelled = await self._tasks.stop(ids)
        for call in calls:
            execution = self._repository.get(call.execution_id)
            if execution and execution.pending:
                if call.execution_id in cancelled:
                    # A task cancelled before its coroutine ran cannot record an outcome.
                    await self._recorder.finish(
                        run_id, call, "cancelled", "Tool execution was cancelled."
                    )
                else:
                    # The action may have taken effect before its outcome could be recorded.
                    await self._recorder.finish(
                        run_id, call, "interrupted", "Tool execution was interrupted."
                    )
        for id in ids:
            self._repository.remove(id)
        self._tasks.forget(run_id, ids)

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from ...application import complete_before_cancellation
from ...application.exceptions import RunToolScopeCloseError
from ...application.run import RunToolScope
from ...application.tool_execution import ToolExecutionRecorder
from ...domain.run import RunId
from ...domain.tool_execution import ToolExecutionRepository
from ._tool_execution_runtime import AsyncioToolExecutionRuntime


class ToolExecutionScope(RunToolScope):
    def __init__(
        self,
        repository: ToolExecutionRepository,
        tasks: AsyncioToolExecutionRuntime,
        recorder: ToolExecutionRecorder,
    ) -> None:
        self._repository = repository
        self._tasks = tasks
        self._recorder = recorder

    @asynccontextmanager
    async def open(self, run_id: RunId) -> AsyncGenerator[None]:
        await self._tasks.open_registration(run_id)
        try:
            yield
        finally:
            try:
                await complete_before_cancellation(self._close(run_id))
            except Exception as error:
                raise RunToolScopeCloseError(
                    f"Could not close tool execution scope for run {run_id.value}."
                ) from error

    async def _close(self, run_id: RunId) -> None:
        calls = await self._tasks.close_registration(run_id)
        ids = [call.execution_id for call in calls]
        cancelled = await self._tasks.stop(ids)
        try:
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
                            run_id,
                            call,
                            "interrupted",
                            "Tool execution was interrupted.",
                        )
        finally:
            for id in ids:
                self._repository.remove(id)
            self._tasks.forget(run_id, ids)

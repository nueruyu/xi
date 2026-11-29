import json
from collections import deque
from collections.abc import Awaitable, Callable, Iterable
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass

from ...domain.run import RunId, ToolExecution, ToolExecutionId, ToolExecutionOutcome
from ._observations import Observe, ToolError, ToolOutput, ToolProgress
from ._tool_tasks import ToolTasks


@dataclass
class _TrackedExecution:
    execution: ToolExecution
    preview: dict[str, str] | None = None

    def receipt(self) -> dict[str, object]:
        result: dict[str, object] = {
            "execution_id": self.execution.id.call_id,
            "tool": self.execution.name,
            "status": self.execution.state,
        }
        if self.preview is not None:
            result["progress"] = self.preview
        return result


class ToolExecutions:
    def __init__(
        self,
        run_id: RunId,
        tasks: ToolTasks,
        observe: Observe,
        describe_result: Callable[[object], str],
    ) -> None:
        self._run_id = run_id
        self._tasks = tasks
        self._observe = observe
        self._describe_result = describe_result
        self._executions: dict[str, _TrackedExecution] = {}
        self._cancelled: deque[ToolExecution] = deque()

    def submit(
        self,
        call_id: str,
        name: str,
        action: Callable[[], Awaitable[object]],
        *,
        access: AbstractAsyncContextManager[object] | None = None,
    ) -> Awaitable[object]:
        if call_id in self._executions:
            raise ValueError("This execution ID was already used in this run.")
        id = ToolExecutionId(self._run_id, call_id)
        tracked = _TrackedExecution(ToolExecution(id, name))
        self._executions[call_id] = tracked

        async def run() -> object:
            try:
                async with access if access is not None else nullcontext():
                    tracked.execution = tracked.execution.start()
                    result = await action()
            except Exception as error:
                await self._observe(
                    ToolError(name, str(error) or type(error).__name__, call_id)
                )
                raise
            await self._observe(
                ToolOutput(name, self._describe_result(result), call_id)
            )
            return result

        def settled(outcome: ToolExecutionOutcome) -> None:
            tracked.execution = tracked.execution.finish(outcome)
            tracked.preview = None
            if outcome == "cancelled":
                self._cancelled.append(tracked.execution)

        try:
            return self._tasks.submit(id, run, settled)
        except Exception:
            del self._executions[call_id]
            raise

    def tracks(self, call_id: str) -> bool:
        return call_id in self._executions

    def receipt(self, call_id: str) -> dict[str, object]:
        return self._executions[call_id].receipt()

    async def report_progress(self, call_id: str, preview: dict[str, str]) -> None:
        tracked = self._executions[call_id]
        tracked.preview = preview
        await self._observe(
            ToolProgress(
                tracked.execution.name, call_id, json.dumps(preview, ensure_ascii=False)
            )
        )

    async def wait(
        self, ids: Iterable[str] | None, timeout: float | None
    ) -> list[dict[str, object]]:
        if ids is None:
            selected = [t for t in self._executions.values() if t.execution.pending]
        else:
            try:
                selected = [self._executions[id] for id in dict.fromkeys(ids)]
            except KeyError as exc:
                raise ValueError("Unknown tool execution ID in this run.") from exc
        if selected and all(t.execution.pending for t in selected):
            await self._tasks.wait_first([t.execution.id for t in selected], timeout)
        return [t.receipt() for t in selected]

    async def close(self) -> None:
        await self._tasks.cancel_all()
        # A task cancelled before its first instruction never enters run().
        while self._cancelled:
            execution = self._cancelled.popleft()
            try:
                await self._observe(
                    ToolError(
                        execution.name,
                        "Tool execution was cancelled.",
                        execution.id.call_id,
                    )
                )
            except BaseException:
                self._cancelled.appendleft(execution)
                raise

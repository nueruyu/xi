from asyncio import CancelledError
from collections.abc import Awaitable, Callable, Iterable
from types import TracebackType

from ...domain.exceptions import ConflictError, RunStoppingError
from ...domain.run import RunId, ToolAccess, ToolExecution, ToolExecutionId
from ._tool_lifecycle import RunToolLifecycle
from ._tool_tasks import ToolTasks


def _receipt(tool: ToolExecution) -> dict[str, object]:
    result: dict[str, object] = {
        "execution_id": tool.id.call_id,
        "tool": tool.name,
        "status": tool.state,
    }
    if tool.preview is not None:
        result["progress"] = tool.preview
    return result


class ToolExecutions:
    def __init__(
        self,
        run_id: RunId,
        lifecycle: RunToolLifecycle,
        tasks: ToolTasks,
    ) -> None:
        self._run_id = run_id
        self._lifecycle = lifecycle
        self._tasks = tasks

    async def submit(
        self,
        call_id: str,
        name: str,
        arguments: str,
        action: Callable[[], Awaitable[object]],
        *,
        access: ToolAccess = ToolAccess.INDEPENDENT,
        describe_result: Callable[[object], str] = str,
    ) -> Awaitable[object]:
        id = ToolExecutionId(self._run_id, call_id)
        await self._lifecycle.accept(id, name, arguments, access)

        async def run() -> object:
            try:
                await self._await_admission(id)
                result = await action()
            except CancelledError:
                await self._lifecycle.settle(
                    id, "cancelled", "Tool execution was cancelled."
                )
                raise
            except Exception as error:
                await self._lifecycle.settle(
                    id, "failed", str(error) or type(error).__name__
                )
                raise
            await self._lifecycle.settle(id, "completed", describe_result(result))
            return result

        try:
            return self._tasks.submit(id, run)
        except Exception as error:
            await self._lifecycle.settle(
                id, "failed", str(error) or type(error).__name__
            )
            raise

    async def _await_admission(self, id: ToolExecutionId) -> None:
        previous_blocker = None
        while True:
            try:
                blocker = await self._lifecycle.admit(id)
            except RunStoppingError as stopped:
                raise CancelledError() from stopped
            if blocker is None:
                return
            if blocker == previous_blocker:
                raise ConflictError("The blocking tool has no live task to wait for.")
            await self._tasks.wait_first([blocker], None)
            previous_blocker = blocker

    async def tracks(self, call_id: str) -> bool:
        run = await self._lifecycle.read(self._run_id)
        return any(t.id.call_id == call_id for t in run.tools)

    async def receipt(self, call_id: str) -> dict[str, object]:
        run = await self._lifecycle.read(self._run_id)
        return _receipt(run.tool(ToolExecutionId(self._run_id, call_id)))

    async def report_progress(self, call_id: str, preview: dict[str, str]) -> None:
        await self._lifecycle.progress(ToolExecutionId(self._run_id, call_id), preview)

    async def wait(
        self, ids: Iterable[str] | None, timeout: float | None
    ) -> list[dict[str, object]]:
        run = await self._lifecycle.read(self._run_id)
        selected = (
            run.pending_tools()
            if ids is None
            else tuple(
                run.tool(ToolExecutionId(run.id, id)) for id in dict.fromkeys(ids)
            )
        )
        if selected and all(tool.pending for tool in selected) and timeout != 0:
            await self._tasks.wait_first([tool.id for tool in selected], timeout)
            run = await self._lifecycle.read(self._run_id)
        return [_receipt(run.tool(tool.id)) for tool in selected]

    async def close(self) -> None:
        cancelled = await self._tasks.cancel_all()
        await self._lifecycle.record_cancellations(self._run_id, cancelled)

    async def __aenter__(self) -> "ToolExecutions":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc is not None:
            await self.close()
            return
        try:
            cancelled = await self._tasks.join_all()
            await self._lifecycle.record_cancellations(self._run_id, cancelled)
            if (await self._lifecycle.read(self._run_id)).pending_tools():
                raise ConflictError("The run still has unfinished tool executions.")
        except BaseException:
            await self.close()
            raise

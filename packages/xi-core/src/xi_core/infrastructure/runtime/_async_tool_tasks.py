import asyncio
from collections.abc import Callable, Collection, Coroutine

from ...application.run import ToolTasks
from ...domain.run import ToolExecutionId


class AsyncToolTasks(ToolTasks):
    def __init__(self) -> None:
        self._cancelled: set[ToolExecutionId] = set()
        self._active: dict[ToolExecutionId, asyncio.Task[object]] = {}

    def submit(
        self,
        id: ToolExecutionId,
        work: Callable[[], Coroutine[None, None, object]],
    ) -> asyncio.Task[object]:
        def finished(task: asyncio.Task[object]) -> None:
            del self._active[id]
            if task.cancelled():
                self._cancelled.add(id)
            else:
                task.exception()  # Consume errors even if the waiting model was cancelled.

        loop = asyncio.get_running_loop()
        task = loop.create_task(work(), name=f"tool {id.call_id} ({id.run_id.value})")
        self._active[id] = task
        task.add_done_callback(finished)
        return task

    async def wait_first(
        self, ids: Collection[ToolExecutionId], timeout: float | None
    ) -> bool:
        if not ids:
            return False
        if any(id not in self._active for id in ids):
            return True
        done, _ = await asyncio.wait(
            [self._active[id] for id in ids],
            timeout=timeout,
            return_when=asyncio.FIRST_COMPLETED,
        )
        return bool(done)

    async def join_all(self) -> Collection[ToolExecutionId]:
        await asyncio.gather(*tuple(self._active.values()), return_exceptions=True)
        return tuple(self._cancelled)

    async def cancel_all(self) -> Collection[ToolExecutionId]:
        for task in self._active.values():
            task.cancel()
        return await self.join_all()

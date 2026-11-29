import asyncio
from collections.abc import Callable, Collection, Coroutine

from ...application.run import ToolTasks
from ...domain.run import ToolExecutionId, ToolExecutionOutcome


class AsyncToolTasks(ToolTasks):
    def __init__(self) -> None:
        self._active: dict[ToolExecutionId, asyncio.Task[object]] = {}

    def submit(
        self,
        id: ToolExecutionId,
        work: Callable[[], Coroutine[None, None, object]],
        settled: Callable[[ToolExecutionOutcome], None],
    ) -> asyncio.Task[object]:
        def finished(task: asyncio.Task[object]) -> None:
            del self._active[id]
            if task.cancelled():
                settled("cancelled")
            elif task.exception() is not None:
                settled("failed")
            else:
                settled("completed")

        loop = asyncio.get_running_loop()
        task = loop.create_task(work(), name=f"tool {id.call_id} ({id.run_id.value})")
        self._active[id] = task
        task.add_done_callback(finished)
        return task

    async def wait_first(
        self, ids: Collection[ToolExecutionId], timeout: float | None
    ) -> None:
        if ids and all(id in self._active for id in ids):
            await asyncio.wait(
                [self._active[id] for id in ids],
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )

    async def cancel_all(self) -> None:
        tasks = tuple(self._active.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

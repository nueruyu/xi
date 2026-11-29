import asyncio
from collections.abc import Collection, Coroutine

from ...domain.exceptions import ConflictError
from ...domain.run import ToolExecutionId


class ToolTaskRunner:
    """Track the live asyncio tasks owned by one run."""

    def __init__(self) -> None:
        self._cancelled: set[ToolExecutionId] = set()
        self._undelivered: dict[ToolExecutionId, asyncio.Task[object]] = {}
        self._active: dict[ToolExecutionId, asyncio.Task[object]] = {}

    def submit(
        self,
        id: ToolExecutionId,
        work: Coroutine[None, None, object],
    ) -> asyncio.Task[object]:
        def finished(task: asyncio.Task[object]) -> None:
            del self._active[id]
            if task.cancelled():
                self._cancelled.add(id)
            else:
                task.exception()  # Consume errors even if the waiting model was cancelled.

        loop = asyncio.get_running_loop()
        task = loop.create_task(work, name=f"tool {id.call_id} ({id.run_id.value})")
        self._undelivered[id] = task
        self._active[id] = task
        task.add_done_callback(finished)
        return task

    async def result(self, id: ToolExecutionId) -> object:
        task = self._undelivered.pop(id, None)
        if task is None:
            raise ConflictError("No undelivered result for this execution.")
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if not task.cancelled():
                self._undelivered[id] = task
            raise

    async def wait_first(
        self, ids: Collection[ToolExecutionId], timeout: float | None
    ) -> None:
        # A missing handle has already finished since the caller read its state.
        if ids and all(id in self._active for id in ids):
            await asyncio.wait(
                [self._active[id] for id in ids],
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )

    async def join_all(self) -> Collection[ToolExecutionId]:
        await asyncio.gather(*tuple(self._active.values()), return_exceptions=True)
        self._undelivered.clear()
        return tuple(self._cancelled)

    async def cancel_all(self) -> Collection[ToolExecutionId]:
        for task in self._active.values():
            task.cancel()
        return await self.join_all()

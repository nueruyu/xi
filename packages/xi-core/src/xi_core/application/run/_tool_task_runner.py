import asyncio
from collections.abc import Collection, Coroutine
from contextlib import AbstractAsyncContextManager, nullcontext
from weakref import WeakValueDictionary

from ...domain.exceptions import ConflictError
from ...domain.run import RunId
from ...domain.tool_execution import ToolConcurrency, ToolExecutionId


class ToolTaskRunner:
    """Live task handles and FIFO workspace access on this event loop."""

    def __init__(self) -> None:
        self._registration: WeakValueDictionary[RunId, asyncio.Lock] = (
            WeakValueDictionary()
        )
        self._transitions: WeakValueDictionary[ToolExecutionId, asyncio.Lock] = (
            WeakValueDictionary()
        )
        self._writers: dict[RunId, asyncio.Lock] = {}
        self._tasks: dict[ToolExecutionId, asyncio.Task[object]] = {}
        self._claimed: set[ToolExecutionId] = set()

    def registration(self, run_id: RunId) -> asyncio.Lock:
        return self._registration.setdefault(run_id, asyncio.Lock())

    def transition(self, id: ToolExecutionId) -> asyncio.Lock:
        return self._transitions.setdefault(id, asyncio.Lock())

    def workspace_access(
        self, run_id: RunId, concurrency: ToolConcurrency
    ) -> AbstractAsyncContextManager[object]:
        if concurrency == ToolConcurrency.EXCLUSIVE_WORKSPACE:
            return self._writers.setdefault(run_id, asyncio.Lock())
        return nullcontext()

    def submit(
        self, id: ToolExecutionId, work: Coroutine[None, None, object]
    ) -> asyncio.Task[object]:
        def observe(task: asyncio.Task[object]) -> None:
            if not task.cancelled():
                task.exception()

        task = asyncio.create_task(work, name=f"tool {id.value}")
        self._tasks[id] = task
        task.add_done_callback(observe)
        return task

    async def result(self, id: ToolExecutionId) -> object:
        task = self._tasks.get(id)
        if task is None or id in self._claimed:
            raise ConflictError("No undelivered result for this execution.")
        self._claimed.add(id)
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if not task.cancelled():
                self._claimed.discard(id)
            raise
        finally:
            if task.done() and id in self._claimed:
                self._tasks.pop(id, None)
                self._claimed.discard(id)

    async def wait_first(
        self, ids: Collection[ToolExecutionId], timeout: float | None
    ) -> None:
        tasks = [self._tasks[id] for id in ids if id in self._tasks]
        if tasks and len(tasks) == len(ids):
            await asyncio.wait(
                tasks, timeout=timeout, return_when=asyncio.FIRST_COMPLETED
            )

    async def stop(self, ids: Collection[ToolExecutionId]) -> set[ToolExecutionId]:
        tasks = {id: self._tasks[id] for id in ids if id in self._tasks}
        for task in tasks.values():
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)
        return {id for id, task in tasks.items() if task.cancelled()}

    def forget(self, run_id: RunId, ids: Collection[ToolExecutionId]) -> None:
        for id in ids:
            self._tasks.pop(id, None)
            self._claimed.discard(id)
        self._writers.pop(run_id, None)

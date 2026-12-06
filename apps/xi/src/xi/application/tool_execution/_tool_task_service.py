import asyncio
from collections.abc import AsyncGenerator, Collection, Coroutine
from contextlib import AbstractAsyncContextManager, asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from weakref import WeakValueDictionary

from ...domain.exceptions import ConflictError
from ...domain.run import RunId
from ...domain.tool_execution import ToolConcurrency, ToolExecutionId
from ..run import RecordedToolCall


@dataclass(slots=True)
class _RunRegistration:
    accepting: bool = True
    calls: list[RecordedToolCall] = field(default_factory=list)


class ToolTaskService:
    """Live task handles and FIFO workspace access on this event loop."""

    def __init__(self) -> None:
        self._registration: WeakValueDictionary[RunId, asyncio.Lock] = (
            WeakValueDictionary()
        )
        self._runs: dict[RunId, _RunRegistration] = {}
        self._writers: dict[RunId, asyncio.Lock] = {}
        self._tasks: dict[ToolExecutionId, asyncio.Task[object]] = {}
        self._claimed: set[ToolExecutionId] = set()

    def _registration_lock(self, run_id: RunId) -> asyncio.Lock:
        return self._registration.setdefault(run_id, asyncio.Lock())

    async def open_registration(self, run_id: RunId) -> None:
        async with self._registration_lock(run_id):
            if run_id in self._runs:
                raise ConflictError("This run already has a tool execution scope.")
            self._runs[run_id] = _RunRegistration()

    @asynccontextmanager
    async def registration(
        self, run_id: RunId, call: RecordedToolCall
    ) -> AsyncGenerator[None]:
        async with self._registration_lock(run_id):
            registration = self._runs.get(run_id)
            if registration is None or not registration.accepting:
                raise ConflictError("This run is not accepting tool executions.")
            registration.calls.append(call)
            yield

    async def close_registration(self, run_id: RunId) -> tuple[RecordedToolCall, ...]:
        async with self._registration_lock(run_id):
            registration = self._runs[run_id]
            registration.accepting = False
            return tuple(registration.calls)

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

    async def take_result(self, id: ToolExecutionId) -> object:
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
        self._runs.pop(run_id, None)

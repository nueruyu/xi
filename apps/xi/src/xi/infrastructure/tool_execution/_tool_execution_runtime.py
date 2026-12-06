import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable, Collection
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from weakref import WeakValueDictionary

from ...application.tool_execution import ToolExecutionRuntime
from ...domain.exceptions import ConflictError
from ...domain.run import RunId
from ...domain.tool_execution import (
    ToolCallReference,
    ToolConcurrency,
    ToolExecutionId,
    ToolExecutionRepository,
)


@dataclass(slots=True)
class _RunRegistration:
    accepting: bool = True
    calls: list[ToolCallReference] = field(default_factory=list[ToolCallReference])


class AsyncioToolExecutionRuntime(ToolExecutionRuntime):
    """Live task handles and FIFO workspace access on this event loop."""

    def __init__(self, repository: ToolExecutionRepository) -> None:
        self._repository = repository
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
        self, run_id: RunId, call: ToolCallReference
    ) -> AsyncGenerator[None]:
        async with self._registration_lock(run_id):
            registration = self._runs.get(run_id)
            if registration is None or not registration.accepting:
                raise ConflictError("This run is not accepting tool executions.")
            registration.calls.append(call)
            try:
                yield
            finally:
                if self._repository.get(call.execution_id) is None:
                    registration.calls.remove(call)

    def calls(self, run_id: RunId) -> tuple[ToolCallReference, ...]:
        registration = self._runs.get(run_id)
        if registration is None:
            return ()
        return tuple(
            call
            for call in registration.calls
            if self._repository.get(call.execution_id) is not None
        )

    async def close_registration(self, run_id: RunId) -> tuple[ToolCallReference, ...]:
        async with self._registration_lock(run_id):
            registration = self._runs[run_id]
            registration.accepting = False
            return tuple(registration.calls)

    @asynccontextmanager
    async def workspace_access(
        self, run_id: RunId, concurrency: ToolConcurrency
    ) -> AsyncGenerator[None]:
        lock = (
            self._writers.setdefault(run_id, asyncio.Lock())
            if concurrency == ToolConcurrency.EXCLUSIVE_WORKSPACE
            else nullcontext()
        )
        async with lock:
            yield

    def submit(
        self, execution_id: ToolExecutionId, work: Callable[[], Awaitable[object]]
    ) -> None:
        async def invoke() -> object:
            return await work()

        def observe(task: asyncio.Task[object]) -> None:
            if not task.cancelled():
                task.exception()

        operation = invoke()
        try:
            task = asyncio.create_task(operation, name=f"tool {execution_id.value}")
        except BaseException:
            operation.close()
            raise
        self._tasks[execution_id] = task
        task.add_done_callback(observe)

    async def take_result(self, execution_id: ToolExecutionId) -> object:
        task = self._tasks.get(execution_id)
        if task is None or execution_id in self._claimed:
            raise ConflictError("No undelivered result for this execution.")
        self._claimed.add(execution_id)
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if not task.cancelled():
                self._claimed.discard(execution_id)
            raise
        finally:
            if task.done() and execution_id in self._claimed:
                self._tasks.pop(execution_id, None)
                self._claimed.discard(execution_id)

    async def wait_first(
        self, execution_ids: Collection[ToolExecutionId], timeout: float | None
    ) -> None:
        tasks = [
            self._tasks[execution_id]
            for execution_id in execution_ids
            if execution_id in self._tasks
        ]
        if tasks and len(tasks) == len(execution_ids):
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

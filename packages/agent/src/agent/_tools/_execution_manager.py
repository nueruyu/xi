import asyncio
import logging
import math
from collections.abc import Awaitable, Callable, Collection
from time import monotonic
from uuid import uuid4

from .._cancellation import complete_before_cancellation
from .._observer import AgentObserver
from ..events import (
    AgentEvent,
    ToolExecutionFinished,
    ToolExecutionProgress,
    ToolExecutionQueued,
    ToolExecutionStarted,
)
from ..exceptions import AgentCleanupError, AgentObservationError, ToolError
from ._execution import ToolExecution, ToolExecutionOutcome
from ._execution_context import ToolExecutionContext, current_execution

_INITIAL_WAIT_SECONDS = 10.0
_log = logging.getLogger(__name__)


class ToolExecutionManager:
    """Own accepted tools and their tasks for one agent run."""

    def __init__(self, observer: AgentObserver) -> None:
        self._observer = observer
        self._admission = asyncio.Lock()
        self._accepting = True
        self._executions: dict[str, ToolExecution] = {}
        self._call_ids: set[str] = set()
        self._transitions: dict[str, asyncio.Lock] = {}
        self._tasks: dict[str, asyncio.Task[object]] = {}
        self._claimed: set[str] = set()
        self._failure: AgentObservationError | None = None

    async def _publish(self, event: AgentEvent) -> None:
        try:
            await self._observer.on_event(event)
        except Exception as error:
            failure = AgentObservationError("Could not record a tool lifecycle event.")
            self._failure = failure
            raise failure from error

    async def submit(
        self,
        name: str,
        call_id: str,
        arguments: object,
        invoke: Callable[[], Awaitable[object]],
        *,
        control: bool = False,
    ) -> str:
        async with self._admission:
            if not self._accepting:
                raise ToolError("This run is not accepting tool executions.")
            if self._failure is not None:
                raise self._failure
            if call_id in self._call_ids:
                raise ToolError("This tool call ID was already used.")
            execution = ToolExecution(uuid4().hex, call_id, name, arguments, control)
            await complete_before_cancellation(self._register(execution))
            task = asyncio.create_task(
                self._execute(execution, invoke), name=f"tool {execution.id}"
            )
            self._tasks[execution.id] = task
            task.add_done_callback(self._observe_task)
            return execution.id

    @staticmethod
    def _observe_task(task: asyncio.Task[object]) -> None:
        if not task.cancelled():
            task.exception()

    async def _register(self, execution: ToolExecution) -> None:
        await self._publish(
            ToolExecutionQueued(
                execution.id, execution.call_id, execution.name, execution.arguments
            )
        )
        self._executions[execution.id] = execution
        self._call_ids.add(execution.call_id)
        self._transitions[execution.id] = asyncio.Lock()

    async def _start(self, id: str) -> None:
        async with self._transitions[id]:
            execution = self._executions[id].start()
            await self._publish(
                ToolExecutionStarted(id, execution.call_id, execution.name)
            )
            self._executions[id] = execution

    async def _finish(
        self, id: str, outcome: ToolExecutionOutcome, result: object
    ) -> None:
        async with self._transitions[id]:
            execution = self._executions[id].finish(outcome)
            await self._publish(
                ToolExecutionFinished(
                    id, execution.call_id, execution.name, outcome, result
                )
            )
            self._executions[id] = execution

    async def _execute(
        self, execution: ToolExecution, invoke: Callable[[], Awaitable[object]]
    ) -> object:
        id = execution.id
        try:
            await complete_before_cancellation(self._start(id))
            token = current_execution.set(ToolExecutionContext(id, self))
            try:
                result = await invoke()
            finally:
                current_execution.reset(token)
        except asyncio.CancelledError as error:
            await complete_before_cancellation(
                self._finish(
                    id, "cancelled", str(error) or "Tool execution was cancelled."
                )
            )
            raise
        except AgentObservationError:
            raise
        except Exception as error:
            await complete_before_cancellation(
                self._finish(id, "failed", str(error) or type(error).__name__)
            )
            raise
        await complete_before_cancellation(self._finish(id, "completed", result))
        return result

    async def report_progress(self, id: str, data: dict[str, object]) -> None:
        async def publish() -> None:
            async with self._transitions[id]:
                execution = self._executions[id].report_progress(data)
                self._executions[id] = execution
                try:
                    await self._observer.on_event(
                        ToolExecutionProgress(
                            id, execution.call_id, execution.name, data.copy()
                        )
                    )
                except Exception:
                    _log.exception("Could not publish progress for tool %s", id)

        await complete_before_cancellation(publish())

    def get(self, id: str) -> ToolExecution:
        execution = self._executions.get(id)
        if execution is None:
            raise ToolError("Unknown tool execution ID in this run.")
        return execution

    def list_executions(self) -> tuple[ToolExecution, ...]:
        return tuple(e for e in self._executions.values() if not e.control)

    async def wait_for_initial_result(self, id: str) -> bool:
        """Return whether the result can be collected without deferral."""
        execution = self.get(id)
        timeout = None if execution.control else _INITIAL_WAIT_SECONDS
        await self.wait_first((id,), timeout)
        task = self._tasks.get(id)
        return not self.get(id).pending or (task is not None and task.done())

    async def wait_first(self, ids: Collection[str], timeout: float | None) -> None:
        if timeout is not None and (not math.isfinite(timeout) or timeout < 0):
            raise ToolError("Wait timeout must be finite and nonnegative.")
        executions = [self.get(id) for id in ids]
        if not executions or timeout == 0 or not all(e.pending for e in executions):
            return
        tasks = [self._tasks[id] for id in ids if id in self._tasks]
        if tasks and len(tasks) == len(ids):
            await asyncio.wait(
                tasks, timeout=timeout, return_when=asyncio.FIRST_COMPLETED
            )

    async def result(self, id: str) -> object:
        task = self._tasks.get(id)
        if task is None or id in self._claimed:
            raise ToolError("No undelivered result for this execution.")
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

    async def close(self) -> None:
        async with self._admission:
            self._accepting = False
            tasks = tuple(self._tasks.values())
        started = monotonic()
        _log.debug(
            "tool.cleanup.started pending=%s",
            [task.get_name() for task in tasks if not task.done()],
        )
        try:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if self._failure is not None:
                raise self._failure
            for execution in self._executions.values():
                if execution.pending:
                    await self._finish(
                        execution.id, "cancelled", "Tool execution was cancelled."
                    )
        except Exception as error:
            raise AgentCleanupError("Could not settle tool executions.") from error
        finally:
            _log.debug(
                "tool.cleanup.finished elapsed=%.3fs pending=%s",
                monotonic() - started,
                [task.get_name() for task in tasks if not task.done()],
            )
            self._tasks.clear()
            self._claimed.clear()

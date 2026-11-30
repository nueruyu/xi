import asyncio
import logging
import math
from collections.abc import AsyncGenerator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TypeVar
from uuid import uuid4

from ...domain.exceptions import ConflictError
from ...domain.run import RunId
from ...domain.tool_execution import (
    ProcessOutput,
    ToolConcurrency,
    ToolExecution,
    ToolExecutionId,
    ToolExecutionOutcome,
    ToolExecutionRepository,
)
from .. import TransactionScope
from .._cancellation import complete_before_cancellation
from ._observations import (
    RecordedToolCall,
    RecordObservation,
    RunObservation,
    ToolCall,
    ToolFinished,
    ToolProgress,
    ToolStarted,
)
from ._query_service import RunQueryService
from ._tool_task_runner import ToolTaskRunner

ToolResult = TypeVar("ToolResult")

_INITIAL_WAIT_SECONDS = 10.0
_log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ToolRegistration:
    name: str
    concurrency: ToolConcurrency


class ToolExecutionService:
    def __init__(
        self,
        repository: ToolExecutionRepository,
        tasks: ToolTaskRunner,
        transaction: TransactionScope,
        record: RecordObservation,
        queries: RunQueryService,
    ) -> None:
        self._repository = repository
        self._tasks = tasks
        self._transaction = transaction
        self._record = record
        self._queries = queries

    async def submit(
        self,
        run_id: RunId,
        call_id: str,
        registration: ToolRegistration,
        arguments: str,
        action: Callable[[], Awaitable[ToolResult]],
        *,
        describe_result: Callable[[ToolResult], str] = str,
    ) -> ToolExecution:
        execution = ToolExecution(
            ToolExecutionId(uuid4().hex), registration.name, registration.concurrency
        )
        call = RecordedToolCall(
            call_id=call_id, name=registration.name, execution_id=execution.id
        )
        async with self._tasks.registration(run_id):
            try:
                await complete_before_cancellation(
                    self._launch(run_id, call, arguments, execution)
                )
            except asyncio.CancelledError:
                if self._repository.get(execution.id) is not None:
                    await complete_before_cancellation(
                        self._finish(
                            run_id, call, "cancelled", "Tool execution was cancelled."
                        )
                    )
                raise
            work = self._execute(run_id, call, execution, action, describe_result)
            try:
                task = self._tasks.submit(execution.id, work)
            except Exception as error:
                work.close()
                await complete_before_cancellation(
                    self._finish(run_id, call, "failed", str(error))
                )
                raise
        await asyncio.wait({task}, timeout=_INITIAL_WAIT_SECONDS)
        return self._get(execution.id)

    async def _launch(
        self,
        run_id: RunId,
        call: RecordedToolCall,
        arguments: str,
        execution: ToolExecution,
    ) -> None:
        async with self._transaction():
            if not await self._queries.is_running(run_id):
                raise ConflictError("Tools can only be launched by a running run.")
            await self._record(
                RunObservation(
                    run_id, ToolCall(call.name, arguments, call.call_id, execution.id)
                )
            )
        self._repository.save(execution)

    async def _execute(
        self,
        run_id: RunId,
        call: RecordedToolCall,
        execution: ToolExecution,
        action: Callable[[], Awaitable[ToolResult]],
        describe_result: Callable[[ToolResult], str],
    ) -> object:
        try:
            async with self._tasks.workspace_access(run_id, execution.concurrency):
                await self._start(run_id, call, execution)
                result = await action()
        except asyncio.CancelledError:
            await complete_before_cancellation(
                self._finish(run_id, call, "cancelled", "Tool execution was cancelled.")
            )
            raise
        except Exception as error:
            await complete_before_cancellation(
                self._finish(run_id, call, "failed", str(error) or type(error).__name__)
            )
            raise
        try:
            detail = describe_result(result)
        except Exception as error:
            _log.warning("Tool result formatting failed (%s)", type(error).__name__)
            detail = "Tool completed. Result details were unavailable."
        await complete_before_cancellation(
            self._finish(run_id, call, "completed", detail)
        )
        return result

    async def _start(
        self, run_id: RunId, call: RecordedToolCall, execution: ToolExecution
    ) -> None:
        async with self._tasks.transition(execution.id):
            async with self._transaction():
                if not await self._queries.is_running(run_id):
                    raise asyncio.CancelledError
                started = execution.start()
                await self._record(
                    RunObservation(run_id, ToolStarted(call.name, call.call_id))
                )
            self._repository.save(started)

    async def _finish(
        self,
        run_id: RunId,
        call: RecordedToolCall,
        outcome: ToolExecutionOutcome,
        detail: str,
    ) -> None:
        async with self._tasks.transition(call.execution_id):
            async with self._transaction():
                finished = self._get(call.execution_id).finish(outcome)
                await self._record(
                    RunObservation(
                        run_id, ToolFinished(call.call_id, call.name, outcome, detail)
                    )
                )
            self._repository.save(finished)

    async def stop(self, run_id: RunId) -> None:
        async with self._tasks.registration(run_id):
            await self._stop(run_id)

    @asynccontextmanager
    async def after_stopping_tools(self, run_id: RunId) -> AsyncGenerator[None]:
        """Drain calls and serialize the workspace release with concurrent launches."""
        async with self._tasks.registration(run_id):
            await self._stop(run_id)
            yield

    async def _stop(self, run_id: RunId) -> None:
        calls = await self._queries.tool_calls(run_id)
        ids = [call.execution_id for call in calls]
        cancelled = await self._tasks.stop(ids)
        for call in calls:
            execution = self._repository.get(call.execution_id)
            if execution and execution.pending:
                if call.execution_id in cancelled:
                    # A task cancelled before its coroutine ran cannot record an outcome.
                    await self._finish(
                        run_id, call, "cancelled", "Tool execution was cancelled."
                    )
                else:
                    # The action may have taken effect before its outcome could be recorded.
                    await self._finish(
                        run_id, call, "interrupted", "Tool execution was interrupted."
                    )
        for id in ids:
            self._repository.remove(id)
        self._tasks.forget(run_id, ids)

    async def take_result(self, id: ToolExecutionId) -> object:
        return await self._tasks.result(id)

    def _get(self, id: ToolExecutionId) -> ToolExecution:
        execution = self._repository.get(id)
        if execution is None:
            raise ConflictError("Unknown tool execution ID.")
        return execution

    async def report_progress(
        self, run_id: RunId, call_id: str, preview: ProcessOutput
    ) -> None:
        calls = await self._queries.tool_calls(run_id, call_id=call_id)
        if not calls:
            raise ConflictError("Unknown tool call ID in this run.")
        call = calls[0]
        async with self._tasks.transition(call.execution_id):
            updated = self._get(call.execution_id).report_progress(preview)
            async with self._transaction():
                await self._record(
                    RunObservation(run_id, ToolProgress(call.name, call_id, preview))
                )
            self._repository.save(updated)

    async def list_executions(self, run_id: RunId) -> list[ToolExecution]:
        calls = await self._queries.tool_calls(run_id)
        return [
            tool
            for call in calls
            if (tool := self._repository.get(call.execution_id)) is not None
        ]

    async def wait_for_any(
        self,
        run_id: RunId,
        execution_ids: Iterable[str] | None,
        timeout_seconds: float | None,
    ) -> list[ToolExecution]:
        if timeout_seconds is not None and (
            not math.isfinite(timeout_seconds) or timeout_seconds < 0
        ):
            raise ValueError("Wait timeout must be finite and nonnegative.")
        if execution_ids is None:
            ids = [
                tool.id for tool in await self.list_executions(run_id) if tool.pending
            ]
        else:
            ids = list(dict.fromkeys(ToolExecutionId(value) for value in execution_ids))
            calls = await self._queries.tool_calls(run_id, execution_ids=ids)
            if len(calls) != len(ids):
                raise ConflictError("Unknown tool execution ID in this run.")
        selected = [self._get(id) for id in ids]
        if selected and timeout_seconds != 0 and all(tool.pending for tool in selected):
            await self._tasks.wait_first(ids, timeout_seconds)
        return [self._get(id) for id in ids]

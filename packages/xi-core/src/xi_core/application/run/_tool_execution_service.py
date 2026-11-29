import asyncio
import logging
import math
from collections.abc import AsyncGenerator, Awaitable, Callable, Collection, Iterable
from contextlib import asynccontextmanager
from typing import Self

from ...domain.exceptions import ConflictError, RunStoppingError
from ...domain.run import (
    Run,
    RunId,
    RunRepository,
    ToolAccess,
    ToolExecutionId,
    ToolExecutionOutcome,
)
from .. import TransactionScope
from .._cancellation import complete_before_cancellation
from ..exceptions import NotFoundError
from ._observations import (
    RecordObservation,
    RunObservation,
    ToolCall,
    ToolProgress,
    ToolStarted,
    record_settlements,
)
from ._query_service import ReadToolExecutions
from ._tool_executor import ToolExecutor, ToolResult
from ._tool_task_runner import ToolTaskRunner
from ._view import ToolExecutionView, ToolOutputPreview

_INITIAL_WAIT_SECONDS = 10.0
_EXCLUSIVE_WORKSPACE_TOOLS = frozenset(
    {"shell", "apply_patch", "commit", "push", "create_pull_request"}
)
_log = logging.getLogger(__name__)


class ToolExecutionService(ToolExecutor):
    def __init__(
        self,
        run_id: RunId,
        runs: RunRepository,
        transaction: TransactionScope,
        record: RecordObservation,
        read_tools: ReadToolExecutions,
    ) -> None:
        self._run_id = run_id
        self._runs = runs
        self._transaction = transaction
        self._record = record
        self._read_tools = read_tools
        self._runner = ToolTaskRunner()
        self._submission_order = asyncio.Lock()
        self._accepting = True

    @classmethod
    @asynccontextmanager
    async def open(
        cls,
        run_id: RunId,
        runs: RunRepository,
        transaction: TransactionScope,
        record: RecordObservation,
        read_tools: ReadToolExecutions,
    ) -> AsyncGenerator[Self]:
        service = cls(run_id, runs, transaction, record, read_tools)
        try:
            yield service
            await service._drain(cancel=False)
            if (await service._read()).pending_tools():
                raise ConflictError("The run still has unfinished tool executions.")
        except BaseException:
            await complete_before_cancellation(service._drain(cancel=True))
            raise

    async def _drain(self, *, cancel: bool) -> None:
        # Finish any in-flight registration before taking the task snapshot.
        async with self._submission_order:
            self._accepting = False
        cancelled = (
            await self._runner.cancel_all() if cancel else await self._runner.join_all()
        )
        await self._record_cancellations(cancelled)

    async def _record_cancellations(self, ids: Collection[ToolExecutionId]) -> None:
        if not ids:
            return
        async with self._transaction():
            run = await self._read()
            updated, facts = run.abandon_tools("cancelled", ids)
            if facts:
                await self._runs.save(updated)
                await record_settlements(self._record, facts)

    async def _read(self) -> Run:
        run = await self._runs.get(self._run_id)
        if run is None:
            raise NotFoundError("Run not found.")
        return run

    async def submit(
        self,
        call_id: str,
        name: str,
        arguments: str,
        action: Callable[[], Awaitable[ToolResult]],
        *,
        describe_result: Callable[[ToolResult], str] = str,
    ) -> ToolExecutionView:
        id = ToolExecutionId(self._run_id, call_id)
        async with self._submission_order:
            if not self._accepting:
                raise ConflictError("The tool execution scope has closed.")
            try:
                await complete_before_cancellation(self._accept(id, name, arguments))
            except asyncio.CancelledError:
                # The call may already be durable, but its action has never started.
                await complete_before_cancellation(self._record_cancellations((id,)))
                raise
            work = self._execute(id, action, describe_result)
            try:
                task = self._runner.submit(id, work)
            except Exception as error:
                work.close()
                await complete_before_cancellation(
                    self._settle(id, "failed", str(error) or type(error).__name__)
                )
                raise
        # A foreground wait must never cancel or restart the underlying task.
        await asyncio.wait({task}, timeout=_INITIAL_WAIT_SECONDS)
        return (await self._selected((id.call_id,)))[0]

    async def _accept(self, id: ToolExecutionId, name: str, arguments: str) -> None:
        async with self._transaction():
            run = await self._read()
            access = (
                ToolAccess.EXCLUSIVE_WORKSPACE
                if name in _EXCLUSIVE_WORKSPACE_TOOLS
                else ToolAccess.INDEPENDENT
            )
            updated = run.accept_tool(id.call_id, name, access)
            await self._runs.save(updated)
            await self._record(
                RunObservation(run.id, ToolCall(name, arguments, id.call_id))
            )

    async def _execute(
        self,
        id: ToolExecutionId,
        action: Callable[[], Awaitable[ToolResult]],
        describe_result: Callable[[ToolResult], str],
    ) -> object:
        try:
            await self._await_admission(id)
            result = await action()
        except asyncio.CancelledError:
            await complete_before_cancellation(
                self._settle(id, "cancelled", "Tool execution was cancelled.")
            )
            raise
        except Exception as error:
            await complete_before_cancellation(
                self._settle(id, "failed", str(error) or type(error).__name__)
            )
            raise
        try:
            detail = describe_result(result)
        except Exception as error:
            _log.warning("Tool result formatting failed (%s)", type(error).__name__)
            detail = "Tool completed. Result details were unavailable."
        await complete_before_cancellation(self._settle(id, "completed", detail))
        return result

    async def _await_admission(self, id: ToolExecutionId) -> None:
        previous_blocker = None
        while True:
            async with self._transaction():
                run = await self._read()
                try:
                    admission = run.admit_tool(id)
                except RunStoppingError as stopped:
                    raise asyncio.CancelledError() from stopped
                if isinstance(admission, Run):
                    await self._runs.save(admission)
                    await self._record(
                        RunObservation(
                            run.id, ToolStarted(admission.tool(id).name, id.call_id)
                        )
                    )
                    return
            blocker = admission
            if blocker == previous_blocker:
                raise ConflictError("The blocking tool has no live task to wait for.")
            await self._runner.wait_first([blocker], None)
            previous_blocker = blocker

    async def _settle(
        self, id: ToolExecutionId, outcome: ToolExecutionOutcome, detail: str
    ) -> None:
        async with self._transaction():
            run = await self._read()
            updated, fact = run.settle_tool(id, outcome, detail)
            await self._runs.save(updated)
            await record_settlements(self._record, (fact,))

    async def take_result(self, call_id: str) -> object:
        return await self._runner.result(ToolExecutionId(self._run_id, call_id))

    async def report_progress(self, call_id: str, preview: ToolOutputPreview) -> None:
        async with self._transaction():
            [tool] = await self._selected((call_id,))
            if tool.state != "running":
                raise ConflictError("Only a running tool can report progress.")
            await self._record(
                RunObservation(self._run_id, ToolProgress(tool.name, call_id, preview))
            )

    async def _selected(
        self, call_ids: tuple[str, ...] | None
    ) -> list[ToolExecutionView]:
        snapshots = await self._read_tools(self._run_id, call_ids)
        if call_ids is None:
            return snapshots
        by_id = {tool.id.call_id: tool for tool in snapshots}
        try:
            return [by_id[id] for id in call_ids]
        except KeyError as error:
            raise ConflictError("Unknown tool execution ID in this run.") from error

    async def wait_for_any(
        self, call_ids: Iterable[str] | None, timeout_seconds: float | None
    ) -> list[ToolExecutionView]:
        if timeout_seconds is not None and (
            not math.isfinite(timeout_seconds) or timeout_seconds < 0
        ):
            raise ValueError("Wait timeout must be finite and nonnegative.")
        ids = None if call_ids is None else tuple(dict.fromkeys(call_ids))
        selected = await self._selected(ids)
        if (
            not selected
            or timeout_seconds == 0
            or any(not tool.pending for tool in selected)
        ):
            return selected
        await self._runner.wait_first([tool.id for tool in selected], timeout_seconds)
        return await self._selected(tuple(tool.id.call_id for tool in selected))

import asyncio
import json
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable, Collection, Iterable
from contextlib import asynccontextmanager
from typing import Self

from ...domain.exceptions import ConflictError, RunStoppingError
from ...domain.run import (
    Run,
    RunId,
    RunRepository,
    ToolAccess,
    ToolExecution,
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
    record_settlements,
)
from ._tool_task_runner import ToolTaskRunner

_INITIAL_WAIT_SECONDS = 10.0
_log = logging.getLogger(__name__)


def _receipt(tool: ToolExecution) -> dict[str, object]:
    result: dict[str, object] = {
        "execution_id": tool.id.call_id,
        "tool": tool.name,
        "status": tool.state,
    }
    if tool.preview is not None:
        result["progress"] = tool.preview
    return result


class ToolExecutionService:
    def __init__(
        self,
        run_id: RunId,
        runs: RunRepository,
        transaction: TransactionScope,
        record: RecordObservation,
    ) -> None:
        self._run_id = run_id
        self._runs = runs
        self._transaction = transaction
        self._record = record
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
    ) -> AsyncGenerator[Self]:
        service = cls(run_id, runs, transaction, record)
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
                await self._runs.save(updated, previous=run)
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
        action: Callable[[], Awaitable[object]],
        *,
        access: ToolAccess = ToolAccess.INDEPENDENT,
        describe_result: Callable[[object], str] = str,
    ) -> asyncio.Task[object]:
        id = ToolExecutionId(self._run_id, call_id)
        async with self._submission_order:
            if not self._accepting:
                raise ConflictError("The tool execution scope has closed.")
            try:
                await complete_before_cancellation(
                    self._accept(id, name, arguments, access)
                )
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
        return task

    async def _accept(
        self, id: ToolExecutionId, name: str, arguments: str, access: ToolAccess
    ) -> None:
        async with self._transaction():
            run = await self._read()
            updated = run.accept_tool(id.call_id, name, access)
            await self._runs.save(updated, previous=run)
            await self._record(
                RunObservation(run.id, ToolCall(name, arguments, id.call_id))
            )

    async def _execute(
        self,
        id: ToolExecutionId,
        action: Callable[[], Awaitable[object]],
        describe_result: Callable[[object], str],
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
                    updated, blocker = run.admit_tool(id)
                except RunStoppingError as stopped:
                    raise asyncio.CancelledError() from stopped
                if blocker is None:
                    await self._runs.save(updated, previous=run)
                    return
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
            await self._runs.save(updated, previous=run)
            await record_settlements(self._record, (fact,))

    async def has_accepted_call(self, call_id: str) -> bool:
        return await self._runs.contains_tool(ToolExecutionId(self._run_id, call_id))

    async def receipt(self, call_id: str) -> dict[str, object]:
        run = await self._read()
        return _receipt(run.tool(ToolExecutionId(run.id, call_id)))

    async def report_progress(self, call_id: str, preview: dict[str, str]) -> None:
        async with self._transaction():
            run = await self._read()
            id = ToolExecutionId(run.id, call_id)
            updated = run.report_tool_progress(id, preview)
            await self._runs.save(updated, previous=run)
            tool = updated.tool(id)
            await self._record(
                RunObservation(
                    run.id,
                    ToolProgress(
                        tool.name, call_id, json.dumps(tool.preview, ensure_ascii=False)
                    ),
                )
            )

    async def wait(
        self, ids: Iterable[str] | None, timeout: float | None
    ) -> list[dict[str, object]]:
        run = await self._read()
        selected = (
            run.pending_tools()
            if ids is None
            else tuple(
                run.tool(ToolExecutionId(run.id, id)) for id in dict.fromkeys(ids)
            )
        )
        if selected and all(tool.pending for tool in selected) and timeout != 0:
            await self._runner.wait_first([tool.id for tool in selected], timeout)
            run = await self._read()
        return [_receipt(run.tool(tool.id)) for tool in selected]

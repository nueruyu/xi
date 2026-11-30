import asyncio
from weakref import WeakValueDictionary

from ...domain.exceptions import ConflictError
from ...domain.run import RunId
from ...domain.tool_execution import (
    ProcessOutput,
    ToolExecution,
    ToolExecutionId,
    ToolExecutionOutcome,
    ToolExecutionRepository,
)
from .. import TransactionScope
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


class ToolExecutionRecorder:
    def __init__(
        self,
        repository: ToolExecutionRepository,
        transaction: TransactionScope,
        record: RecordObservation,
        queries: RunQueryService,
    ) -> None:
        self._repository = repository
        self._transaction = transaction
        self._record = record
        self._queries = queries
        self._transitions: WeakValueDictionary[ToolExecutionId, asyncio.Lock] = (
            WeakValueDictionary()
        )

    def _transition(self, id: ToolExecutionId) -> asyncio.Lock:
        return self._transitions.setdefault(id, asyncio.Lock())

    async def launch(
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

    async def start(
        self, run_id: RunId, call: RecordedToolCall, execution: ToolExecution
    ) -> None:
        async with self._transition(execution.id):
            async with self._transaction():
                if not await self._queries.is_running(run_id):
                    raise asyncio.CancelledError
                started = execution.start()
                await self._record(
                    RunObservation(run_id, ToolStarted(call.name, call.call_id))
                )
            self._repository.save(started)

    async def finish(
        self,
        run_id: RunId,
        call: RecordedToolCall,
        outcome: ToolExecutionOutcome,
        detail: str,
    ) -> None:
        async with self._transition(call.execution_id):
            async with self._transaction():
                finished = self._repository.require(call.execution_id).finish(outcome)
                await self._record(
                    RunObservation(
                        run_id, ToolFinished(call.call_id, call.name, outcome, detail)
                    )
                )
            self._repository.save(finished)

    async def progress(
        self, run_id: RunId, call: RecordedToolCall, preview: ProcessOutput
    ) -> None:
        async with self._transition(call.execution_id):
            updated = self._repository.require(call.execution_id).report_progress(
                preview
            )
            async with self._transaction():
                await self._record(
                    RunObservation(
                        run_id, ToolProgress(call.name, call.call_id, preview)
                    )
                )
            self._repository.save(updated)

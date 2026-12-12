from collections.abc import Awaitable, Callable

from ....domain.run import RunId, RunRepository
from ....domain.session import SessionRepository
from ....domain.tool_execution import ToolCallReference
from ... import HistoryRecorder, TransactionScope
from .._history import record_status
from .._observations import (
    RecordObservation,
    RunObservation,
    ToolFinished,
)


class RecoverInterruptedRuns:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
        record: RecordObservation,
        unfinished_tool_calls: Callable[[RunId], Awaitable[list[ToolCallReference]]],
        history: HistoryRecorder,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._history = history
        self._record = record
        self._unfinished_tool_calls = unfinished_tool_calls
        self._transaction_scope = transaction_scope

    async def execute(self) -> None:
        async with self._transaction_scope():
            for run_id in await self._runs.executing():
                run = await self._runs.get(run_id)
                if run is None:
                    raise RuntimeError("An executing run must still exist.")
                session = await self._sessions.get(run.session_id)
                if session is None:
                    raise RuntimeError("An executing run must have a session.")
                for call in await self._unfinished_tool_calls(run_id):
                    await self._record(
                        RunObservation(
                            run_id,
                            ToolFinished(
                                call.call_id,
                                call.name,
                                "interrupted",
                                "Tool execution was interrupted.",
                                call.execution_id,
                            ),
                        )
                    )
                finished = run.finish(
                    "process_lost", "The previous process stopped during this run."
                )
                await self._runs.save(finished)
                await record_status(self._history, finished)
                await self._sessions.save(session.release_workspace(run.id))

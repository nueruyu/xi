from collections.abc import Awaitable, Callable

from ....domain.run import RunId, RunRepository
from ....domain.session import SessionRepository
from ... import TransactionScope
from .._observations import (
    RecordedToolCall,
    RecordObservation,
    RunObservation,
    ToolSettlement,
)


class RecoverInterruptedRuns:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
        record: RecordObservation,
        unfinished_tool_calls: Callable[[RunId], Awaitable[list[RecordedToolCall]]],
    ) -> None:
        self._sessions = sessions
        self._runs = runs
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
                            ToolSettlement(
                                call.call_id,
                                call.name,
                                "interrupted",
                                "Tool execution was interrupted.",
                            ),
                        )
                    )
                await self._runs.save(
                    run.finish(
                        "process_lost", "The previous process stopped during this run."
                    )
                )
                await self._sessions.save(session.release_workspace(run.id))

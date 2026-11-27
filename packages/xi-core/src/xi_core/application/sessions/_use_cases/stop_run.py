from ....domain.session import RunId, RunRepository, SessionId
from ... import TransactionScope
from .._active_runs import ActiveRunTasks
from .._activity import RunEvent
from .._activity_log import RunActivityLog
from .._load import load_run


class StopRun:
    def __init__(
        self,
        runs: RunRepository,
        activity: RunActivityLog,
        active_runs: ActiveRunTasks,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._activity = activity
        self._active_runs = active_runs
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: str, run_id: str) -> None:
        async with self._transaction_scope():
            current = await load_run(
                self._runs, RunId(run_id), session_id=SessionId(session_id)
            )
            run = current.request_stop()
            if run is not current:
                await self._runs.save(run)
                await self._activity.append(
                    RunEvent(run.id, "stopping", "Stop requested.")
                )
        self._active_runs.cancel(run.id)

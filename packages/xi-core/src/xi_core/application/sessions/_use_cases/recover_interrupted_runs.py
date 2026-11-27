from ....domain.session import RunRepository, SessionRepository
from ... import TransactionScope
from .._activity import RunEvent
from .._activity_log import RunActivityLog
from .._load import load_run, load_session


class RecoverInterruptedRuns:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        activity: RunActivityLog,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._activity = activity
        self._transaction_scope = transaction_scope

    async def execute(self) -> None:
        async with self._transaction_scope():
            for run_id in await self._runs.executing():
                current = await load_run(self._runs, run_id)
                session = await load_session(self._sessions, current.session_id)
                run = current.recover_interruption()
                await self._runs.save(run)
                await self._sessions.save(session.release_workspace(run.id))
                await self._activity.append(
                    RunEvent(
                        run.id,
                        run.status,
                        "The previous process stopped during this run.",
                    )
                )

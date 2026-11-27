from ....domain.run import RunRepository
from ....domain.session import SessionRepository
from ... import TransactionScope


class RecoverInterruptedRuns:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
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
                await self._runs.save(
                    run.recover_interruption(
                        "The previous process stopped during this run."
                    )
                )
                await self._sessions.save(session.release_workspace(run.id))

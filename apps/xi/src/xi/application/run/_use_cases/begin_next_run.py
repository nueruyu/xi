from dataclasses import dataclass

from ....domain.run import Run, RunRepository
from ....domain.session import Session, SessionRepository
from ... import TransactionScope


@dataclass(frozen=True, slots=True)
class StartedRun:
    run: Run
    session: Session


class BeginNextRun:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(self) -> StartedRun | None:
        async with self._transaction_scope():
            queued = await self._runs.next_queued()
            if queued is None:
                return None
            session = await self._sessions.get(queued.session_id)
            if session is None:
                raise RuntimeError("A queued run must have a session.")
            run = queued.start()
            reserved = session.reserve_workspace(run.id)
            await self._runs.save(run)
            await self._sessions.save(reserved)
            return StartedRun(run, reserved)

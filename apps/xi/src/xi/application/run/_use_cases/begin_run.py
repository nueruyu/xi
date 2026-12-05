from dataclasses import dataclass

from ....domain.run import Run, RunId, RunRepository
from ....domain.session import Session, SessionId, SessionRepository
from ... import TransactionScope


@dataclass(frozen=True, slots=True)
class StartedRun:
    run: Run
    session: Session


class BeginRun:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: SessionId, run_id: RunId
    ) -> StartedRun | None:
        async with self._transaction_scope():
            queued = await self._runs.get_in_session(session_id, run_id)
            if queued is None or queued.status != "queued":
                return None
            session = await self._sessions.get(queued.session_id)
            if session is None:
                raise RuntimeError("A queued run must have a session.")
            if session.deleting or session.active_run_id is not None:
                return None
            run = queued.start()
            reserved = session.reserve_workspace(run.id)
            await self._runs.save(run)
            await self._sessions.save(reserved)
            return StartedRun(run, reserved)

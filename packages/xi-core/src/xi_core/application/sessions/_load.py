from ...domain.session import (
    Run,
    RunId,
    RunRepository,
    Session,
    SessionId,
    SessionRepository,
)
from ..exceptions import NotFoundError


async def load_session(sessions: SessionRepository, session_id: SessionId) -> Session:
    session = await sessions.get(session_id)
    if session is None:
        raise NotFoundError("Session not found.")
    return session


async def load_run(
    runs: RunRepository, run_id: RunId, *, session_id: SessionId | None = None
) -> Run:
    run = await runs.get(run_id)
    if run is None or (session_id is not None and run.session_id != session_id):
        raise NotFoundError(
            "Run not found in this session."
            if session_id is not None
            else "Run not found."
        )
    return run

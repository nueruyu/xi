from ...domain.run import RunId
from ...domain.session import SessionRepository


async def record_run_activity(sessions: SessionRepository, run_id: RunId) -> None:
    session = await sessions.get_for_run(run_id)
    if session is None:
        raise RuntimeError("A run must belong to a session.")
    await sessions.save(session.record_activity())

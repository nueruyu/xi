from ....domain.session import SessionId, SessionRepository
from ...exceptions import NotFoundError
from .._dto import SessionPolicyDTO


class GetSessionPolicy:
    def __init__(self, sessions: SessionRepository) -> None:
        self._sessions = sessions

    async def execute(self, session_id: str) -> SessionPolicyDTO:
        session = await self._sessions.get(SessionId(session_id))
        if session is None:
            raise NotFoundError("Session not found.")
        return SessionPolicyDTO(
            environment=session.environment.policy,
            inherited_https_hosts=session.environment.https_hosts,
            session=session.policy,
        )

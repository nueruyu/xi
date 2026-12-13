from ....domain.session import SessionId, SessionRepository
from ...exceptions import NotFoundError
from .._authorization_service import PublicationAuthorizationService
from .._dto import PublicationApprovalsDTO, approvals_dto


class GetPublicationApprovals:
    def __init__(
        self, sessions: SessionRepository, approvals: PublicationAuthorizationService
    ) -> None:
        self._sessions = sessions
        self._approvals = approvals

    async def execute(self, session_id: str) -> PublicationApprovalsDTO:
        identifier = SessionId(session_id)
        session = await self._sessions.get(identifier)
        if session is None:
            raise NotFoundError("Session not found.")
        return approvals_dto(
            self._approvals.state(identifier), session.managed_targets or ()
        )

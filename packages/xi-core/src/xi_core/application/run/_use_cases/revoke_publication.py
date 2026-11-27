from ....domain.session import SessionId, SessionRepository
from ...exceptions import NotFoundError
from .._approval_dto import PublicationScopeDTO
from .._approvals import PublicationApprovals


class RevokePublication:
    def __init__(
        self, sessions: SessionRepository, approvals: PublicationApprovals
    ) -> None:
        self._sessions = sessions
        self._approvals = approvals

    async def execute(self, session_id: str, request: PublicationScopeDTO) -> None:
        identifier = SessionId(session_id)
        if await self._sessions.get(identifier) is None:
            raise NotFoundError("Session not found.")
        self._approvals.revoke(identifier, request.scope())

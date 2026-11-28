from ....domain.session import SessionId, SessionRepository
from ... import TransactionScope
from ...exceptions import NotFoundError
from .._dto import SaveSessionPolicyRequest, SessionPolicyDTO


class SaveRepositoryPolicy:
    def __init__(
        self, sessions: SessionRepository, transaction_scope: TransactionScope
    ) -> None:
        self._sessions = sessions
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: str, request: SaveSessionPolicyRequest
    ) -> SessionPolicyDTO:
        async with self._transaction_scope():
            current = await self._sessions.get(SessionId(session_id))
            if current is None:
                raise NotFoundError("Session not found.")
            session = current.with_repository_policy(request.session)
            await self._sessions.save(session)
        return SessionPolicyDTO(
            environment=session.environment.repository_policy,
            session=session.repository_policy,
        )

from ...domain.session import ManagedTarget, SessionId, SessionRepository
from .. import TransactionScope
from ..exceptions import NotFoundError


class ManagedTargetService:
    def __init__(
        self, sessions: SessionRepository, transaction_scope: TransactionScope
    ) -> None:
        self._sessions = sessions
        self._transaction_scope = transaction_scope

    async def set(
        self, session_id: SessionId, target: ManagedTarget, *, managed: bool
    ) -> None:
        async with self._transaction_scope():
            session = await self._sessions.get(session_id)
            if session is None:
                raise NotFoundError("Session not found.")
            updated = session.with_managed_target(target, managed=managed)
            if updated != session:
                await self._sessions.save(updated)

    async def promote(self, session_id: SessionId, target: ManagedTarget) -> bool:
        async with self._transaction_scope():
            session = await self._sessions.get(session_id)
            if session is None:
                return False
            updated = session.promote_managed_target(target)
            if updated is None:
                return False
            if updated != session:
                await self._sessions.save(updated)
            return True

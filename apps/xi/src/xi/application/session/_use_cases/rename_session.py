from ....domain.session import SessionId, SessionRepository, SessionSummaryRepository
from ... import TransactionScope
from ...exceptions import NotFoundError
from .._dto import RenameSessionRequest, SessionDTO
from .._mapping import session_dto, session_view


class RenameSession:
    def __init__(
        self,
        sessions: SessionRepository,
        summaries: SessionSummaryRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._summaries = summaries
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: str, request: RenameSessionRequest
    ) -> SessionDTO:
        async with self._transaction_scope():
            current = await self._sessions.get(SessionId(session_id))
            if current is None:
                raise NotFoundError("Session not found.")
            session = current.rename(request.title)
            await self._sessions.save(session)
            summary = await self._summaries.checkpoint(session.id)
        return session_dto(
            session_view(
                session, summary.summary.title if summary is not None else None
            )
        )

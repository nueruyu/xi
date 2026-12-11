from ....domain.session import SessionId, SessionRepository, SessionSummaryRepository
from ...exceptions import NotFoundError
from .._dto import SessionSummaryDTO


class GetSessionSummary:
    def __init__(
        self, sessions: SessionRepository, summaries: SessionSummaryRepository
    ) -> None:
        self._sessions = sessions
        self._summaries = summaries

    async def execute(self, session_id: str) -> SessionSummaryDTO | None:
        identity = SessionId(session_id)
        if await self._sessions.get(identity) is None:
            raise NotFoundError("Session not found.")
        checkpoint = await self._summaries.checkpoint(identity)
        if checkpoint is None:
            return None
        summary = checkpoint.summary
        return SessionSummaryDTO(title=summary.title, content=summary.content)

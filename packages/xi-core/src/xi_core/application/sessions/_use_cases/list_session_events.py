from ....domain.session import SessionId, SessionRepository
from ...exceptions import NotFoundError
from ...run import activity_dto
from .._dto import ListSessionEventsResponse
from .._queries import SessionQueries


class ListSessionEvents:
    def __init__(self, queries: SessionQueries, sessions: SessionRepository) -> None:
        self._queries = queries
        self._sessions = sessions

    async def execute(self, session_id: str, cursor: int) -> ListSessionEventsResponse:
        identifier = SessionId(session_id)
        if await self._sessions.get(identifier) is None:
            raise NotFoundError("Session not found.")
        events = await self._queries.events_after(identifier, cursor)
        return ListSessionEventsResponse(
            events=[activity_dto(event) for event in events]
        )

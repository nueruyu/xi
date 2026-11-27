from ....domain.session import SessionId, SessionRepository
from .._dto import ListSessionEventsResponse
from .._load import load_session
from .._mapping import event_dto
from .._queries import SessionQueries


class ListSessionEvents:
    def __init__(self, queries: SessionQueries, sessions: SessionRepository) -> None:
        self._queries = queries
        self._sessions = sessions

    async def execute(self, session_id: str, cursor: int) -> ListSessionEventsResponse:
        identifier = SessionId(session_id)
        await load_session(self._sessions, identifier)
        events = await self._queries.events_after(identifier, cursor)
        return ListSessionEventsResponse(events=[event_dto(event) for event in events])

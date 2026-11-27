from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import SessionTimelineEntryDTO
from .._mapping import timeline_entry_dto
from .._query_service import SessionQueryService


class GetSessionEvent:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str, event_id: int) -> SessionTimelineEntryDTO:
        event = await self._queries.event(SessionId(session_id), event_id)
        if event is None:
            raise NotFoundError("Event not found.")
        return timeline_entry_dto(event)

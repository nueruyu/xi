from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import SearchableMessagesResponse
from .._mapping import searchable_messages_dto
from .._query_service import SessionQueryService


class GetSearchableMessages:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str) -> SearchableMessagesResponse:
        detail = await self._queries.searchable_messages(SessionId(session_id))
        if detail is None:
            raise NotFoundError("Session not found.")
        return searchable_messages_dto(detail)

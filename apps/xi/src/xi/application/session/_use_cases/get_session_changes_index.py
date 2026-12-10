from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import SessionHistoryIndexResponse
from .._mapping import history_index_dto
from .._query_service import SessionQueryService


class GetSessionChangesIndex:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str) -> SessionHistoryIndexResponse:
        detail = await self._queries.changes_index(SessionId(session_id))
        if detail is None:
            raise NotFoundError("Session not found.")
        return history_index_dto(detail)

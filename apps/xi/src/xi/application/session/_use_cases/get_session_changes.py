from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import SessionChangesResponse
from .._mapping import session_changes_dto
from .._query_service import SessionQueryService


class GetSessionChanges:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str) -> SessionChangesResponse:
        detail = await self._queries.session_changes(SessionId(session_id))
        if detail is None:
            raise NotFoundError("Session not found.")
        return session_changes_dto(detail)

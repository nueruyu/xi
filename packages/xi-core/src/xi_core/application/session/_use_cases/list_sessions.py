from .._dto import ListSessionsResponse
from .._mapping import session_dto
from .._query_service import SessionQueryService


class ListSessions:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self) -> ListSessionsResponse:
        return ListSessionsResponse(
            sessions=[
                session_dto(session) for session in await self._queries.list_sessions()
            ]
        )

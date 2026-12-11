from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import RunListResponse
from .._mapping import run_list_dto
from .._query_service import SessionQueryService


class GetRunList:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str) -> RunListResponse:
        detail = await self._queries.run_list(SessionId(session_id))
        if detail is None:
            raise NotFoundError("Session not found.")
        return run_list_dto(detail)

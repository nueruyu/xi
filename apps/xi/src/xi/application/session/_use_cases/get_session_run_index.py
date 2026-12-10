from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import SessionRunIndexResponse
from .._mapping import run_index_dto
from .._query_service import SessionQueryService


class GetSessionRunIndex:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str) -> SessionRunIndexResponse:
        detail = await self._queries.run_index(SessionId(session_id))
        if detail is None:
            raise NotFoundError("Session not found.")
        return run_index_dto(detail)

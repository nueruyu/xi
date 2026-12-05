from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._query_service import HistoryQueryService


class GetSessionPatch:
    def __init__(self, queries: HistoryQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str, event_id: int) -> str:
        patch = await self._queries.patch(SessionId(session_id), event_id)
        if patch is None:
            raise NotFoundError("Patch not found.")
        return patch

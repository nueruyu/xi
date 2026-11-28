from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._query_service import SessionQueryService


class GetMessageBodies:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str, ids: list[int]) -> dict[int, str]:
        bodies = await self._queries.message_bodies(SessionId(session_id), ids)
        if len(bodies) != len(set(ids)):
            raise NotFoundError("Message not found in this session.")
        return bodies

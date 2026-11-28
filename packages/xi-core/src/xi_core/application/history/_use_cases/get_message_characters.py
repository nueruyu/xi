from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._query_service import HistoryQueryService


class GetMessageCharacters:
    def __init__(self, queries: HistoryQueryService) -> None:
        self._queries = queries

    async def execute(
        self, session_id: str, ids: list[int], *, bucketed: bool = False
    ) -> dict[int, str | None]:
        characters = await self._queries.message_characters(
            SessionId(session_id), ids, bucketed=bucketed
        )
        if len(characters) != len(set(ids)):
            raise NotFoundError("Message not found in this session.")
        return characters

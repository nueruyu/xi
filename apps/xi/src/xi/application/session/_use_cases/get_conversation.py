from ....domain.run import RunId
from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import GetConversationResponse
from .._mapping import conversation_dto
from .._query_service import SessionQueryService
from .._view import ConversationPageDirection, ConversationPageRequest


class GetConversation:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(
        self,
        session_id: str,
        run_page: ConversationPageDirection = "latest",
        run_anchor: str | None = None,
    ) -> GetConversationResponse:
        if (run_page != "latest") != (run_anchor is not None):
            raise ValueError(
                "A run page anchor is required only for before, after, and at."
            )
        page = ConversationPageRequest(
            run_page, RunId(run_anchor) if run_anchor else None
        )
        detail = await self._queries.conversation_page(SessionId(session_id), page)
        if detail is None:
            raise NotFoundError("Session not found.")
        return conversation_dto(detail)

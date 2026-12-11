from ....domain.run import RunId
from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import GetRunEventPageResponse
from .._mapping import run_event_page_dto
from .._query_service import SessionQueryService


class GetRunEventPage:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(
        self,
        session_id: str,
        run_id: str | None,
        cursor: int = 0,
        *,
        summarize_patches: bool = False,
        page_size: int = 64,
    ) -> GetRunEventPageResponse:
        detail = await self._queries.run_event_page(
            SessionId(session_id),
            RunId(run_id) if run_id is not None else None,
            cursor,
            page_size,
            summarize_patches=summarize_patches,
        )
        if detail is None:
            raise NotFoundError("Session not found.")
        return run_event_page_dto(detail)

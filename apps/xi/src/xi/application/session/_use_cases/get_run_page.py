from ....domain.run import RunId
from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import GetRunPageResponse
from .._mapping import run_page_dto
from .._query_service import SessionQueryService
from .._view import RunPageDirection, RunPageRequest


class GetRunPage:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(
        self,
        session_id: str,
        run_page: RunPageDirection = "latest",
        run_anchor: str | None = None,
    ) -> GetRunPageResponse:
        if (run_page != "latest") != (run_anchor is not None):
            raise ValueError(
                "A run page anchor is required only for before, after, and at."
            )
        page = RunPageRequest(
            run_page, RunId(run_anchor) if run_anchor else None
        )
        detail = await self._queries.run_page(SessionId(session_id), page)
        if detail is None:
            raise NotFoundError("Session not found.")
        return run_page_dto(detail)

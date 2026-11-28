from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import ListSessionRunsResponse, run_dto
from .._query_service import RunQueryService


class ListSessionRuns:
    def __init__(self, queries: RunQueryService) -> None:
        self._queries = queries

    async def execute(
        self, session_id: str, after: int | None = None
    ) -> ListSessionRunsResponse:
        page = await self._queries.runs(SessionId(session_id), after)
        if page is None:
            raise NotFoundError("Session not found.")
        return ListSessionRunsResponse(
            runs=[run_dto(run) for run in page.runs],
            session_usage=page.session_usage,
            partial=after is not None,
        )

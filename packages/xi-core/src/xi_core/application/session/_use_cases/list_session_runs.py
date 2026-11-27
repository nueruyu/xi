from ....domain.session import SessionId
from ...exceptions import NotFoundError
from ...run import run_dto
from .._dto import ListSessionRunsResponse
from .._query_service import SessionQueryService


class ListSessionRuns:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(
        self, session_id: str, after: int | None = None
    ) -> ListSessionRunsResponse:
        runs = await self._queries.runs(SessionId(session_id), after)
        if runs is None:
            raise NotFoundError("Session not found.")
        return ListSessionRunsResponse(
            runs=[run_dto(run) for run in runs], partial=after is not None
        )

from ....domain.session import SessionId
from ...exceptions import NotFoundError
from ...run import SessionUsage
from .._dto import GetSessionResponse
from .._mapping import session_detail_dto
from .._query_service import SessionQueryService


class GetSession:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str) -> GetSessionResponse:
        detail = await self._queries.full_history(SessionId(session_id))
        if detail is None:
            raise NotFoundError("Session not found.")
        snapshot = session_detail_dto(detail)
        snapshot.session_usage = SessionUsage.from_runs(
            (run.status, run.usage, run.metrics) for run in detail.runs
        )
        return snapshot

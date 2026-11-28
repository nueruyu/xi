from ....domain.run import RunId
from ....domain.session import SessionId
from ...exceptions import NotFoundError
from ...run import RunDTO, run_dto
from .._query_service import SessionQueryService


class GetSessionRun:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(self, session_id: str, run_id: str) -> RunDTO:
        run = await self._queries.run(SessionId(session_id), RunId(run_id))
        if run is None:
            raise NotFoundError("Run not found in this session.")
        return run_dto(run)

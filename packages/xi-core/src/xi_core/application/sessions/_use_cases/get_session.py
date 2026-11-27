from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import GetSessionResponse
from .._mapping import event_dto, run_dto, session_dto
from .._queries import SessionQueries


class GetSession:
    def __init__(self, queries: SessionQueries) -> None:
        self._queries = queries

    async def execute(self, session_id: str) -> GetSessionResponse:
        detail = await self._queries.detail(SessionId(session_id))
        if detail is None:
            raise NotFoundError("Session not found.")
        return GetSessionResponse(
            session=session_dto(detail.session),
            runs=[run_dto(run) for run in detail.runs],
            events=[event_dto(event) for event in detail.events],
        )

from ....domain.session import SessionId
from ...exceptions import NotFoundError
from ...run import run_dto
from .._dto import GetSessionResponse
from .._mapping import session_dto, timeline_entry_dto
from .._query_service import SessionQueryService


class GetSession:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(
        self, session_id: str, *, defer_patches: bool = False
    ) -> GetSessionResponse:
        detail = await self._queries.detail(
            SessionId(session_id), defer_patches=defer_patches
        )
        if detail is None:
            raise NotFoundError("Session not found.")
        return GetSessionResponse(
            session=session_dto(detail.session),
            runs=[run_dto(run) for run in detail.runs],
            events=[timeline_entry_dto(event) for event in detail.timeline],
        )

from ....domain.run import RunId
from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import GetSessionResponse
from .._mapping import session_detail_dto
from .._query_service import SessionQueryService


class GetRunHistory:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(
        self,
        session_id: str,
        run_id: str | None,
        cursor: int = 0,
        *,
        summarize_patches: bool = False,
        page_size: int | None = None,
    ) -> GetSessionResponse:
        detail = await self._queries.run_history(
            SessionId(session_id),
            RunId(run_id) if run_id is not None else None,
            cursor,
            page_size,
            summarize_patches=summarize_patches,
        )
        if detail is None:
            raise NotFoundError("Session not found.")
        return session_detail_dto(detail)

from ....domain.run import RunId
from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import RunHistoryPageResponse
from .._mapping import timeline_entry_dto
from .._query_service import HistoryQueryService


class ReadRunHistoryPage:
    def __init__(self, queries: HistoryQueryService) -> None:
        self._queries = queries

    async def execute(
        self,
        session_id: str,
        run_ids: list[str],
        after: int,
        *,
        defer_patch_inputs: bool = False,
    ) -> RunHistoryPageResponse:
        page = await self._queries.read_run_history_page(
            SessionId(session_id),
            tuple(map(RunId, run_ids)),
            after,
            defer_patch_inputs=defer_patch_inputs,
        )
        if page is None:
            raise NotFoundError("Session not found.")
        return RunHistoryPageResponse(
            events=[timeline_entry_dto(entry) for entry in page.entries],
            next_cursor=page.next_cursor,
        )

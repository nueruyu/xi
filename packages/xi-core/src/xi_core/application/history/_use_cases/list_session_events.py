from ....domain.run import RunId
from ....domain.session import SessionId
from ...exceptions import NotFoundError
from .._dto import ListSessionEventsResponse
from .._mapping import timeline_entry_dto
from .._query_service import HistoryQueryService


class ListSessionEvents:
    def __init__(self, queries: HistoryQueryService) -> None:
        self._queries = queries

    async def execute(
        self,
        session_id: str,
        cursor: int,
        *,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        run_id: str | None = None,
        run_ids: list[str] | None = None,
        summarize_patches: bool = False,
        through: int | None = None,
        tools_only: bool = False,
    ) -> ListSessionEventsResponse:
        identifier = SessionId(session_id)
        events = await self._queries.timeline_after(
            identifier,
            cursor,
            defer_patches=defer_patches,
            compact=compact,
            defer_patch_inputs=defer_patch_inputs,
            through=through,
            tools_only=tools_only,
            summarize_patches=summarize_patches,
            run_id=RunId(run_id) if run_id is not None else None,
            run_ids=tuple(map(RunId, run_ids)) if run_ids is not None else None,
        )
        if events is None:
            raise NotFoundError("Session not found.")
        return ListSessionEventsResponse(
            events=[timeline_entry_dto(event) for event in events]
        )

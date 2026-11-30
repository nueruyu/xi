from ....domain.session import SessionId
from ...exceptions import NotFoundError
from ...run import SessionUsage
from .._dto import GetSessionResponse
from .._mapping import session_detail_dto
from .._query_service import SessionQueryService


class GetSession:
    def __init__(self, queries: SessionQueryService) -> None:
        self._queries = queries

    async def execute(
        self,
        session_id: str,
        *,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        include_events: bool = True,
        run_previews: bool = False,
        defer_old_tools: bool = False,
        defer_old_instructions: bool = False,
        limit_activity: bool = False,
        message_window: int | None = None,
    ) -> GetSessionResponse:
        detail = await self._queries.detail(
            SessionId(session_id),
            defer_patches=defer_patches,
            compact=compact,
            defer_patch_inputs=defer_patch_inputs,
            include_events=include_events,
            run_previews=run_previews,
            defer_old_tools=defer_old_tools,
            defer_old_instructions=defer_old_instructions,
            limit_activity=limit_activity,
            message_window=message_window,
        )
        if detail is None:
            raise NotFoundError("Session not found.")
        snapshot = session_detail_dto(detail)
        snapshot.session_usage = SessionUsage.from_runs(
            (run.status, run.usage) for run in detail.runs
        )
        return snapshot

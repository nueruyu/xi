from ....domain.run import RunId
from ....domain.session import SessionId
from ...exceptions import NotFoundError
from ...run import SessionUsage
from .._dto import GetSessionResponse
from .._mapping import session_detail_dto
from .._query_service import SessionQueryService
from .._view import ConversationPageDirection, ConversationPageRequest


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
        changes_index: bool = False,
        defer_old_tools: bool = False,
        defer_old_instructions: bool = False,
        limit_activity: bool = False,
        message_window: int | None = None,
        run_page: ConversationPageDirection | None = None,
        run_anchor: str | None = None,
    ) -> GetSessionResponse:
        needs_anchor = run_page is not None and run_page != "latest"
        if needs_anchor != (run_anchor is not None):
            raise ValueError(
                "A run page anchor is required only for before, after, and at."
            )
        page = (
            ConversationPageRequest(run_page, RunId(run_anchor) if run_anchor else None)
            if run_page is not None
            else None
        )
        detail = await self._queries.detail(
            SessionId(session_id),
            defer_patches=defer_patches,
            compact=compact,
            defer_patch_inputs=defer_patch_inputs,
            include_events=include_events,
            run_previews=run_previews,
            changes_index=changes_index,
            defer_old_tools=defer_old_tools,
            defer_old_instructions=defer_old_instructions,
            limit_activity=limit_activity,
            message_window=message_window,
            page=page,
        )
        if detail is None:
            raise NotFoundError("Session not found.")
        snapshot = session_detail_dto(detail)
        if detail.conversation_page is not None:
            snapshot.session_usage = detail.conversation_page.session_usage
        elif not changes_index:
            snapshot.session_usage = SessionUsage.from_runs(
                (run.status, run.usage, run.metrics) for run in detail.runs
            )
        return snapshot

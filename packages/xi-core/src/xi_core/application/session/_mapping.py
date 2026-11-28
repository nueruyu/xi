from ...domain.session import Session
from ..run import run_dto
from ._dto import GetSessionResponse, SessionDTO, SessionTimelineEntryDTO
from ._view import SessionDetail, SessionTimelineEntry, SessionView


def session_view(session: Session) -> SessionView:
    return SessionView(
        session.id,
        session.environment_id,
        session.environment.name,
        tuple(repo.slug for repo in session.environment.repositories),
        session.title,
        session.created_at,
        session.deleting,
    )


def session_dto(view: SessionView) -> SessionDTO:
    return SessionDTO(
        id=view.id.value,
        environment_id=view.environment_id.value,
        environment_name=view.environment_name,
        repositories=list(view.repositories),
        title=view.title,
        created_at=view.created_at,
        deleting=view.deleting,
    )


def timeline_entry_dto(
    entry: SessionTimelineEntry, *, summarize_patches: bool = False
) -> SessionTimelineEntryDTO:
    diff_lines = (
        len(entry.text.splitlines())
        if summarize_patches
        and entry.kind in {"diff", "run_diff"}
        and entry.detail is None
        else None
    )
    return SessionTimelineEntryDTO(
        id=entry.cursor,
        run_id=entry.run_id.value,
        kind=entry.kind,
        text=entry.text if diff_lines is None else "",
        diff_lines=diff_lines,
        detail=entry.detail,
        repository=entry.repository,
        tool_call_id=entry.tool_call_id,
        observed_at=entry.observed_at,
        detail_deferred=entry.detail_deferred,
        text_deferred=entry.text_deferred,
    )


def session_detail_dto(
    detail: SessionDetail, *, summarize_patches: bool = False
) -> GetSessionResponse:
    return GetSessionResponse(
        history_through=detail.history_through,
        session=session_dto(detail.session),
        runs=[run_dto(run) for run in detail.runs],
        events=[
            timeline_entry_dto(event, summarize_patches=summarize_patches)
            for event in detail.timeline
        ],
    )

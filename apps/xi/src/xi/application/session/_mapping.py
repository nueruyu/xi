import json
from dataclasses import asdict

from ...domain.session import Session
from ..history import SessionTimelineEntryDTO, timeline_entry_dto
from ..run import run_dto
from ._dto import (
    ConversationPageDTO,
    ConversationStartDTO,
    GetSessionResponse,
    SessionDTO,
    SessionSummaryDTO,
)
from ._view import SessionDetail, SessionView


def session_view(session: Session, summary_title: str | None = None) -> SessionView:
    return SessionView(
        session.id,
        session.environment_id,
        session.environment.name,
        tuple(repo.slug for repo in session.environment.repositories),
        session.title,
        session.created_at,
        session.deleting,
        summary_title,
    )


def session_dto(view: SessionView) -> SessionDTO:
    return SessionDTO(
        id=view.id.value,
        environment_id=view.environment_id.value,
        environment_name=view.environment_name,
        repositories=list(view.repositories),
        title=view.title,
        summary_title=view.summary_title,
        created_at=view.created_at,
        deleting=view.deleting,
    )


def session_detail_dto(detail: SessionDetail) -> GetSessionResponse:
    start = detail.conversation_start
    page = detail.conversation_page
    events = [timeline_entry_dto(event) for event in detail.timeline]
    if detail.tool_history_summaries:
        # Keep the legacy wire representation for clients requesting deferred tools.
        events.extend(
            SessionTimelineEntryDTO(
                id=summary.through_event_id,
                run_id=summary.run_id.value,
                kind="tool_history",
                text=str(summary.event_count),
                detail=json.dumps(
                    dict(
                        calls=summary.calls,
                        failed=summary.failed,
                        cancelled=summary.cancelled,
                        interrupted=summary.interrupted,
                        groups=[asdict(group) for group in summary.groups],
                    )
                ),
                repository=None,
            )
            for summary in detail.tool_history_summaries
        )
        events.sort(key=lambda event: event.id)
    return GetSessionResponse(
        summary=SessionSummaryDTO(
            title=detail.summary.title, content=detail.summary.content
        )
        if detail.summary is not None
        else None,
        conversation_page=ConversationPageDTO(
            first_run_number=page.first_run_number,
            total_runs=page.total_runs,
            active_run_id=page.active_run_id.value if page.active_run_id else None,
            active_status=page.active_status,
            queued_runs=page.queued_runs,
        )
        if page
        else None,
        history_through=detail.history_through,
        conversation_start=ConversationStartDTO(
            covered_run_ids=[run_id.value for run_id in start.covered_run_ids],
            live_resume_cursor=start.live_resume_cursor,
        )
        if start is not None
        else None,
        session=session_dto(detail.session),
        runs=[run_dto(run) for run in detail.runs],
        events=events,
    )

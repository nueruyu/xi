import json
from dataclasses import asdict

from ...domain.session import Session, SessionSummary
from ..history import SessionTimelineEntryDTO, timeline_entry_dto
from ..run import run_dto
from ._dto import (
    GetRunEventPageResponse,
    GetRunPageResponse,
    GetSessionResponse,
    RunListResponse,
    RunPageInfoDTO,
    RunPageStartDTO,
    SearchableMessagesResponse,
    SessionChangesResponse,
    SessionDTO,
    SessionSummaryDTO,
)
from ._view import (
    RunEventPage,
    RunList,
    RunPage,
    SearchableMessages,
    SessionChanges,
    SessionHistory,
    SessionView,
)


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


def _run_page_events(detail: RunPage) -> list[SessionTimelineEntryDTO]:
    events = [timeline_entry_dto(event) for event in detail.timeline]
    if detail.tool_history_summaries:
        # The conversation page includes deferred tool groups as summary records.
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
    return events


def _summary_dto(summary: SessionSummary | None) -> SessionSummaryDTO | None:
    if summary is None:
        return None
    return SessionSummaryDTO(title=summary.title, content=summary.content)


def session_detail_dto(detail: SessionHistory) -> GetSessionResponse:
    return GetSessionResponse(
        summary=_summary_dto(detail.summary),
        session=session_dto(detail.session),
        runs=[run_dto(run) for run in detail.runs],
        events=[timeline_entry_dto(event) for event in detail.timeline],
    )


def run_page_dto(detail: RunPage) -> GetRunPageResponse:
    page = detail.run_page_info
    start = detail.run_page_start
    return GetRunPageResponse(
        summary=_summary_dto(detail.summary),
        session_usage=page.session_usage,
        session=session_dto(detail.session),
        runs=[run_dto(run) for run in detail.runs],
        events=_run_page_events(detail),
        run_page_info=RunPageInfoDTO(
            first_run_number=page.first_run_number,
            total_runs=page.total_runs,
            active_run_id=page.active_run_id.value if page.active_run_id else None,
            active_status=page.active_status,
            queued_runs=page.queued_runs,
        ),
        run_page_start=RunPageStartDTO(
            covered_run_ids=[run_id.value for run_id in start.covered_run_ids],
            live_resume_cursor=start.live_resume_cursor,
        ),
    )


def searchable_messages_dto(detail: SearchableMessages) -> SearchableMessagesResponse:
    return SearchableMessagesResponse(
        runs=[run_dto(run) for run in detail.runs],
        events=[timeline_entry_dto(event) for event in detail.timeline],
    )


def session_changes_dto(detail: SessionChanges) -> SessionChangesResponse:
    return SessionChangesResponse(
        runs=[run_dto(run) for run in detail.runs],
        events=[timeline_entry_dto(event) for event in detail.timeline],
    )


def run_list_dto(detail: RunList) -> RunListResponse:
    return RunListResponse(
        summary=_summary_dto(detail.summary),
        session=session_dto(detail.session),
        runs=[run_dto(run) for run in detail.runs],
    )


def run_event_page_dto(detail: RunEventPage) -> GetRunEventPageResponse:
    return GetRunEventPageResponse(
        runs=[run_dto(run) for run in detail.runs],
        events=[timeline_entry_dto(event) for event in detail.timeline],
        history_through=detail.history_through,
    )

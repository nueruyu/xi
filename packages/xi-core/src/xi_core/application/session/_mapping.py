from ...domain.session import Session
from ._dto import SessionDTO, SessionTimelineEntryDTO
from ._view import SessionTimelineEntry, SessionView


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


def timeline_entry_dto(entry: SessionTimelineEntry) -> SessionTimelineEntryDTO:
    return SessionTimelineEntryDTO(
        id=entry.cursor,
        run_id=entry.run_id.value,
        kind=entry.kind,
        text=entry.text,
        detail=entry.detail,
        repository=entry.repository,
        tool_call_id=entry.tool_call_id,
        observed_at=entry.observed_at,
    )

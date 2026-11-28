from ...domain.session import Session
from ..history import timeline_entry_dto
from ..run import run_dto
from ._dto import GetSessionResponse, SessionDTO
from ._view import SessionDetail, SessionView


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


def session_detail_dto(detail: SessionDetail) -> GetSessionResponse:
    return GetSessionResponse(
        history_through=detail.history_through,
        session=session_dto(detail.session),
        runs=[run_dto(run) for run in detail.runs],
        events=[timeline_entry_dto(event) for event in detail.timeline],
    )

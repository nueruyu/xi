from ...domain.session import Session
from ._dto import SessionDTO


def session_dto(session: Session) -> SessionDTO:
    return SessionDTO(
        id=session.id.value,
        environment_id=session.environment_id.value,
        environment_name=session.environment.name,
        repositories=[repo.slug for repo in session.environment.repositories],
        title=session.title,
        created_at=session.created_at,
        deleting=session.deleting,
    )

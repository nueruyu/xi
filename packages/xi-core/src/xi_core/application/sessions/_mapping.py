from ...domain.session import Run, Session
from ._activity import RunEvent
from ._dto import RunDTO, RunEventDTO, SessionDTO
from ._queries import RunSummary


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


def run_dto(run: Run | RunSummary) -> RunDTO:
    return RunDTO(
        id=run.id.value,
        prompt=run.initial_instruction.prompt if isinstance(run, Run) else run.prompt,
        publication=run.publication,
        status=run.status,
        created_at=run.created_at,
    )


def event_dto(event: RunEvent) -> RunEventDTO:
    return RunEventDTO(
        id=event.id,
        run_id=event.run_id.value,
        kind=event.kind,
        text=event.text,
        detail=event.detail,
        repository=event.repository,
    )

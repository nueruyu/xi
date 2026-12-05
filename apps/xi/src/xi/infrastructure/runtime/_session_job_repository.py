from ...domain.session import SessionId
from ...domain.session_job import SessionJob, SessionJobId, SessionJobRepository


class InMemorySessionJobRepository(SessionJobRepository):
    def __init__(self) -> None:
        self._jobs: dict[SessionJobId, SessionJob] = {}

    def get(self, job_id: SessionJobId) -> SessionJob | None:
        return self._jobs.get(job_id)

    def save(self, job: SessionJob) -> None:
        self._jobs[job.id] = job

    def list(self, session_id: SessionId | None = None) -> tuple[SessionJob, ...]:
        return tuple(
            job
            for job in self._jobs.values()
            if session_id is None or job.session_id == session_id
        )

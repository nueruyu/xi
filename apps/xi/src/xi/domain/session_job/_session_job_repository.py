from abc import ABC, abstractmethod

from ..session import SessionId
from ._session_job import SessionJob, SessionJobId


class SessionJobRepository(ABC):
    @abstractmethod
    def get(self, job_id: SessionJobId) -> SessionJob | None: ...

    @abstractmethod
    def save(self, job: SessionJob) -> None: ...

    @abstractmethod
    def list(self, session_id: SessionId | None = None) -> tuple[SessionJob, ...]:
        """Return jobs in insertion order, including their terminal states."""
        ...

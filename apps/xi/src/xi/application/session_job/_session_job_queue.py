from abc import ABC, abstractmethod

from ...domain.session import SessionId
from ...domain.session_job import JobOperation


class SessionJobQueue(ABC):
    """Register queue changes within the current application transaction."""

    @abstractmethod
    async def enqueue(self, session_id: SessionId, operation: JobOperation) -> None: ...

    @abstractmethod
    async def enqueue_next(
        self, session_id: SessionId, operation: JobOperation
    ) -> None: ...

    @abstractmethod
    async def cancel(self, session_id: SessionId, operation: JobOperation) -> None: ...

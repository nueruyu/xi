from collections.abc import Callable

from ...application.session_job import SessionJobQueue, SessionJobService
from ...domain.session import SessionId
from ...domain.session_job import JobOperation


class InMemorySessionJobQueue(SessionJobQueue):
    def __init__(
        self,
        jobs: SessionJobService,
        after_commit: Callable[[Callable[[], None]], None],
    ) -> None:
        self._jobs = jobs
        self._after_commit = after_commit

    async def enqueue(self, session_id: SessionId, operation: JobOperation) -> None:
        def register() -> None:
            self._jobs.enqueue(session_id, operation)

        self._after_commit(register)

    async def enqueue_next(
        self, session_id: SessionId, operation: JobOperation
    ) -> None:
        def register() -> None:
            self._jobs.enqueue_next(session_id, operation)

        self._after_commit(register)

    async def cancel(self, session_id: SessionId, operation: JobOperation) -> None:
        def cancel() -> None:
            for job in self._jobs.list(session_id):
                if job.operation == operation and not job.terminal:
                    self._jobs.cancel(job.id)

        self._after_commit(cancel)

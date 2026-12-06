import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from ...domain.session import SessionId
from ...domain.session_job import (
    JobOperation,
    JobOutcome,
    SessionJob,
    SessionJobId,
    SessionJobRepository,
)
from ..exceptions import NotFoundError


class SessionJobService:
    """Manage jobs on the application event loop without awaiting state changes."""

    def __init__(self, repository: SessionJobRepository) -> None:
        self._repository = repository
        self._changed = asyncio.Event()

    def enqueue_next(
        self, session_id: SessionId, operation: JobOperation
    ) -> SessionJobId:
        return self._enqueue(session_id, operation, next_job=True)

    def enqueue(self, session_id: SessionId, operation: JobOperation) -> SessionJobId:
        return self._enqueue(session_id, operation, next_job=False)

    def _enqueue(
        self, session_id: SessionId, operation: JobOperation, *, next_job: bool
    ) -> SessionJobId:
        jobs = self.list(session_id)
        for job in jobs:
            if job.operation == operation and not job.terminal:
                return job.id
        orders = [job.queue_order for job in jobs if job.status == "queued"]
        order = min(orders, default=0) - 1 if next_job else max(orders, default=0) + 1
        job = SessionJob(
            SessionJobId(uuid4().hex),
            session_id,
            operation,
            "queued",
            datetime.now(UTC),
            queue_order=order,
        )
        self._save(job)
        return job.id

    def get(self, job_id: SessionJobId) -> SessionJob:
        job = self._repository.get(job_id)
        if job is None:
            raise NotFoundError("Session job not found.")
        return job

    def list(self, session_id: SessionId | None = None) -> tuple[SessionJob, ...]:
        return self._repository.list(session_id)

    async def wait(
        self, job_id: SessionJobId, timeout: float | None = None
    ) -> SessionJob:
        async with asyncio.timeout(timeout):
            while True:
                changed = self._changed
                job = self.get(job_id)
                if job.terminal:
                    return job
                await changed.wait()

    def cancel(self, job_id: SessionJobId) -> None:
        job = self.get(job_id)
        updated = job.cancel(datetime.now(UTC))
        if updated is not job:
            self._save(updated)

    def claim_ready(self) -> tuple[SessionJob, ...]:
        jobs = self.list()
        occupied = {job.session_id for job in jobs if job.executing}
        claimed: list[SessionJob] = []
        for job in sorted(jobs, key=lambda item: item.queue_order):
            if job.status != "queued" or job.session_id in occupied:
                continue
            started = job.start(datetime.now(UTC))
            self._save(started)
            claimed.append(started)
            occupied.add(started.session_id)
        return tuple(claimed)

    def finish(
        self, job_id: SessionJobId, outcome: JobOutcome, error: str | None = None
    ) -> None:
        self._save(self.get(job_id).finish(outcome, datetime.now(UTC), error))

    def _save(self, job: SessionJob) -> None:
        self._repository.save(job)
        self._changed.set()
        self._changed = asyncio.Event()

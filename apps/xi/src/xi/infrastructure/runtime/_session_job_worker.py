import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

from ...application.session_job import SessionJobService
from ...domain.session_job import JobOperation, JobOutcome, SessionJob, SessionJobId

_logger = logging.getLogger(__name__)
_POLL_INTERVAL = 0.25


@dataclass(frozen=True, slots=True)
class JobResult:
    outcome: JobOutcome
    error: str | None = None


JobHandler = Callable[[SessionJob], Awaitable[JobResult]]


class SessionJobWorker:
    def __init__(
        self,
        jobs: SessionJobService,
        handlers: Mapping[type[JobOperation], JobHandler],
        *,
        poll_interval: float = _POLL_INTERVAL,
    ) -> None:
        self._jobs = jobs
        self._handlers = handlers
        self._poll_interval = poll_interval

    async def run(self) -> None:
        active: dict[SessionJobId, asyncio.Task[JobResult]] = {}
        try:
            while True:
                self._settle(active)
                for job in self._jobs.claim_ready():
                    active[job.id] = asyncio.create_task(self._execute(job))
                for job_id, task in active.items():
                    if self._jobs.get(job_id).status == "cancelling":
                        self._cancel(task)
                await asyncio.sleep(self._poll_interval)
        finally:
            for task in active.values():
                self._cancel(task)
            await asyncio.gather(*active.values(), return_exceptions=True)
            self._settle(active)

    @staticmethod
    def _cancel(task: asyncio.Task[JobResult]) -> None:
        if not task.done() and not task.cancelling():
            task.cancel()

    async def _execute(self, job: SessionJob) -> JobResult:
        handler = self._handlers.get(type(job.operation))
        if handler is None:
            raise RuntimeError(f"No handler for {type(job.operation).__name__}.")
        return await handler(job)

    def _settle(self, active: dict[SessionJobId, asyncio.Task[JobResult]]) -> None:
        for job_id, task in tuple(active.items()):
            if not task.done():
                continue
            try:
                result = task.result()
            except asyncio.CancelledError:
                outcome: JobOutcome = (
                    "cancelled"
                    if self._jobs.get(job_id).status == "cancelling"
                    else "interrupted"
                )
                result = JobResult(outcome)
            except Exception as error:
                _logger.exception("Session job %s failed", job_id.value)
                result = JobResult("failed", str(error))
            self._jobs.finish(job_id, result.outcome, result.error)
            del active[job_id]

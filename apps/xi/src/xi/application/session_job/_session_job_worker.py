import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

from ...domain.session_job import JobOperation, JobOutcome, SessionJob, SessionJobId
from ._session_job_service import SessionJobService

_logger = logging.getLogger(__name__)
_POLL_INTERVAL = 0.25


@dataclass(frozen=True, slots=True)
class JobResult:
    outcome: JobOutcome
    error: str | None = None


class JobControl:
    def __init__(self) -> None:
        self.cancelled = asyncio.Event()
        self.shutting_down = False

    def cancel(self, *, shutdown: bool = False) -> None:
        self.shutting_down = self.shutting_down or shutdown
        self.cancelled.set()


JobHandler = Callable[[SessionJob, JobControl], Awaitable[JobResult]]


@dataclass(frozen=True, slots=True)
class _RunningJob:
    task: asyncio.Task[JobResult]
    control: JobControl


class SessionJobWorker:
    def __init__(
        self,
        jobs: SessionJobService,
        handlers: Mapping[type[JobOperation], JobHandler],
        synchronize: Callable[[], Awaitable[None]],
        *,
        poll_interval: float = _POLL_INTERVAL,
    ) -> None:
        self._jobs = jobs
        self._handlers = handlers
        self._synchronize = synchronize
        self._poll_interval = poll_interval

    async def run(self) -> None:
        active: dict[SessionJobId, _RunningJob] = {}
        try:
            while True:
                self._settle(active)
                try:
                    await self._synchronize()
                except Exception:
                    _logger.exception("Could not synchronize session jobs")
                else:
                    for job in self._jobs.claim_ready():
                        control = JobControl()
                        active[job.id] = _RunningJob(
                            asyncio.create_task(self._execute(job, control)), control
                        )
                for job_id, running in active.items():
                    if self._jobs.get(job_id).status == "cancelling":
                        running.control.cancel()
                await asyncio.sleep(self._poll_interval)
        finally:
            for running in active.values():
                running.control.cancel(shutdown=True)
            await asyncio.gather(
                *(running.task for running in active.values()), return_exceptions=True
            )
            self._settle(active)

    async def _execute(self, job: SessionJob, control: JobControl) -> JobResult:
        handler = self._handlers.get(type(job.operation))
        if handler is None:
            raise RuntimeError(f"No handler for {type(job.operation).__name__}.")
        return await handler(job, control)

    def _settle(self, active: dict[SessionJobId, _RunningJob]) -> None:
        for job_id, running in tuple(active.items()):
            if not running.task.done():
                continue
            try:
                result = running.task.result()
            except asyncio.CancelledError:
                result = JobResult("interrupted", "Job execution was interrupted.")
            except Exception as error:
                _logger.exception("Session job %s failed", job_id.value)
                result = JobResult("failed", str(error))
            self._jobs.finish(job_id, result.outcome, result.error)
            del active[job_id]

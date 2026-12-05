from collections.abc import Awaitable, Callable

from ...domain.run import RunRepository
from ...domain.session_job import RunExecution
from ..session_job import SessionJobService


class RunJobReconciler:
    """Rebuild transient execution jobs from committed Run records."""

    def __init__(
        self,
        runs: RunRepository,
        jobs: SessionJobService,
        cancel_queued: Callable[[str, str], Awaitable[None]],
    ) -> None:
        self._runs = runs
        self._jobs = jobs
        self._cancel_queued = cancel_queued

    async def synchronize(self) -> None:
        queued = await self._runs.queued()
        stopping = set(await self._runs.stop_requested())
        queued_ids = {(run.session_id, run.id) for run in queued}
        jobs = self._jobs.list()
        by_run = {(job.session_id, job.operation.run_id): job for job in jobs}
        for run in queued:
            job = by_run.get((run.session_id, run.id))
            if job is None or job.status in {"completed", "failed", "interrupted"}:
                self._jobs.enqueue(run.session_id, RunExecution(run.id))
            elif job.status == "cancelled":
                await self._cancel_queued(run.session_id.value, run.id.value)

        for job in jobs:
            run_id = job.operation.run_id
            if job.status == "queued" and (job.session_id, run_id) not in queued_ids:
                self._jobs.cancel(job.id)
            elif job.status == "running" and run_id in stopping:
                self._jobs.cancel(job.id)

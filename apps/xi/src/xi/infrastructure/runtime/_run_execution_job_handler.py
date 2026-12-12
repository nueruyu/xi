import asyncio
import logging
from collections.abc import Callable

from ...application.run import ExecuteRun
from ...application.session import RefreshSessionTitle
from ...domain.run import RunId, RunStatus
from ...domain.session import SessionId
from ...domain.session_job import JobOutcome, RunExecution, SessionJob
from ._session_job_worker import JobResult

_SESSION_TITLE_TIMEOUT_SECONDS = 15
_logger = logging.getLogger(__name__)
_RUN_JOB_OUTCOMES: dict[RunStatus, JobOutcome] = {
    "completed": "completed",
    "failed": "failed",
    "stopped": "cancelled",
    "cancelled": "cancelled",
    "interrupted": "interrupted",
}


class RunExecutionJobHandler:
    def __init__(
        self,
        execute_run: ExecuteRun,
        refresh_session_title: RefreshSessionTitle,
        summary_committed: Callable[[SessionId, RunId | None], None],
    ) -> None:
        self._execute_run = execute_run
        self._refresh_session_title = refresh_session_title
        self._summary_committed = summary_committed

    async def __call__(self, job: SessionJob) -> JobResult:
        assert isinstance(job.operation, RunExecution)
        run_id = job.operation.run_id
        async with asyncio.TaskGroup() as tasks:

            def on_started() -> None:
                tasks.create_task(self._refresh_title(job.session_id, run_id))

            status = await self._execute_run.execute(
                job.session_id, run_id, on_started=on_started
            )
        return JobResult(_RUN_JOB_OUTCOMES[status])

    async def _refresh_title(self, session_id: SessionId, run_id: RunId) -> None:
        try:
            async with asyncio.timeout(_SESSION_TITLE_TIMEOUT_SECONDS):
                await self._refresh_session_title.execute(session_id, run_id)
                self._summary_committed(session_id, None)
        except Exception:
            _logger.exception(
                "Session title generation failed for %s", session_id.value
            )

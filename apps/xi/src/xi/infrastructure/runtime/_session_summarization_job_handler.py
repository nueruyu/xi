from collections.abc import Callable

from ...application.session import SummarizeSession
from ...domain.run import RunId
from ...domain.session import SessionId
from ...domain.session_job import SessionJob, SessionSummarization
from ._session_job_worker import JobResult


class SessionSummarizationJobHandler:
    def __init__(
        self,
        summarize_session: SummarizeSession,
        summary_committed: Callable[[SessionId, RunId | None], None],
    ) -> None:
        self._summarize_session = summarize_session
        self._summary_committed = summary_committed

    async def __call__(self, job: SessionJob) -> JobResult:
        assert isinstance(job.operation, SessionSummarization)

        def committed(run_id: RunId | None) -> None:
            self._summary_committed(job.session_id, run_id)

        await self._summarize_session.execute(
            job.session_id,
            job.operation.through_run_id,
            on_summary_committed=committed,
        )
        return JobResult("completed")

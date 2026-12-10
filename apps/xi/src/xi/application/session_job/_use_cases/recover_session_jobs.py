from ....domain.run import RunRepository
from ....domain.session import SessionSummaryRepository
from ....domain.session_job import RunExecution, RunSummarization, SessionSummarization
from ... import TransactionScope
from .._session_job_queue import SessionJobQueue


class RecoverSessionJobs:
    def __init__(
        self,
        runs: RunRepository,
        summaries: SessionSummaryRepository,
        queue: SessionJobQueue,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._summaries = summaries
        self._queue = queue
        self._transaction_scope = transaction_scope

    async def execute(self) -> None:
        async with self._transaction_scope():
            for run in await self._runs.unsummarized():
                await self._queue.enqueue(run.session_id, RunSummarization(run.id))
            for run in await self._runs.queued():
                await self._queue.enqueue(run.session_id, RunExecution(run.id))
            for session_id, run_id in (
                await self._summaries.pending_sessions()
            ).items():
                await self._queue.enqueue(session_id, SessionSummarization(run_id))

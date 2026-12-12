from ....domain.run import RunRepository
from ....domain.session import SessionSummaryRepository
from ... import TransactionScope
from .._enqueue_run_execution import enqueue_run_execution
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
            for run in await self._runs.queued():
                await enqueue_run_execution(
                    run, self._runs, self._summaries, self._queue
                )

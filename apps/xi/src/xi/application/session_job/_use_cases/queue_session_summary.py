from ....domain.session import SessionId, SessionSummaryRepository
from ....domain.session_job import SessionSummarization
from ... import TransactionScope
from .._session_job_queue import SessionJobQueue


class QueueSessionSummary:
    def __init__(
        self,
        summaries: SessionSummaryRepository,
        queue: SessionJobQueue,
        transaction_scope: TransactionScope,
    ) -> None:
        self._summaries = summaries
        self._queue = queue
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: SessionId) -> None:
        async with self._transaction_scope():
            run_id = await self._summaries.pending_run(session_id)
            if run_id is not None:
                await self._queue.enqueue(session_id, SessionSummarization(run_id))

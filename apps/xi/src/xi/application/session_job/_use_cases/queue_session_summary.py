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
            current = await self._summaries.next_input(session_id)
            if current is not None:
                await self._queue.enqueue(
                    session_id, SessionSummarization(current.run_id)
                )

from ....domain.run import RunId
from ....domain.session import (
    SessionId,
    SessionSummaryRepository,
)
from ... import TransactionScope
from .._session_summarizer import SessionSummarizer


class SummarizeSession:
    def __init__(
        self,
        summaries: SessionSummaryRepository,
        summarizer: SessionSummarizer,
        transaction_scope: TransactionScope,
    ) -> None:
        self._summaries = summaries
        self._summarizer = summarizer
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: SessionId, run_id: RunId) -> None:
        async with self._transaction_scope():
            previous = await self._summaries.checkpoint(session_id)
            current = await self._summaries.pending_run(session_id)
        if current != run_id:
            return
        content = await self._summarizer.summarize(session_id, previous, run_id)
        async with self._transaction_scope():
            await self._summaries.advance(
                session_id,
                run_id,
                content,
                after=previous.run_id if previous is not None else None,
            )

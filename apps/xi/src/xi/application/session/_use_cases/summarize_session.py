from ....domain.run import RunId
from ....domain.session import (
    SessionId,
    SessionSummaryCheckpoint,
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

    async def initialize(self, session_id: SessionId) -> None:
        source = await self._summaries.initial_prompt(session_id)
        if source is None:
            return
        run_id, prompt = source
        summary = await self._summarizer.summarize_initial(run_id, prompt)
        async with self._transaction_scope():
            await self._summaries.initialize(session_id, summary)

    async def execute(self, session_id: SessionId, run_id: RunId) -> None:
        async with self._transaction_scope():
            previous = await self._summaries.checkpoint(session_id)
            current = await self._summaries.next_input(session_id)
        if current is None or current.run_id != run_id:
            return
        summary = await self._summarizer.summarize(
            previous.summary if previous is not None else None, current
        )
        async with self._transaction_scope():
            await self._summaries.advance(
                session_id,
                SessionSummaryCheckpoint(current.run_id, summary),
                after=previous.run_id if previous is not None else None,
            )

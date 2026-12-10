from ....domain.run import RunId, RunRepository
from ....domain.session import (
    SessionId,
    SessionSummaryRepository,
)
from ... import TransactionScope
from .._session_summarizer import SessionSummarizer


class RefreshSessionTitle:
    def __init__(
        self,
        summaries: SessionSummaryRepository,
        runs: RunRepository,
        summarizer: SessionSummarizer,
        transaction_scope: TransactionScope,
    ) -> None:
        self._summaries = summaries
        self._runs = runs
        self._summarizer = summarizer
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: SessionId, run_id: RunId) -> None:
        run = await self._runs.get_in_session(session_id, run_id)
        if run is None or run.status in ("queued", "cancelled"):
            return
        previous = await self._summaries.checkpoint(session_id)
        title = await self._summarizer.suggest_title(
            session_id,
            previous.summary if previous is not None else None,
            run_id,
            run.initial_instruction.prompt,
        )
        async with self._transaction_scope():
            await self._summaries.update_title(session_id, title)

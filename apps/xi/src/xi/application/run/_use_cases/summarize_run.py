from ....domain.run import RunId, RunRepository, RunSummary
from ....domain.session import SessionId
from ... import TransactionScope
from .._run_summarizer import RunSummarizer


class SummarizeRun:
    def __init__(
        self,
        runs: RunRepository,
        summarizer: RunSummarizer,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._summarizer = summarizer
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: SessionId, run_id: RunId) -> None:
        run = await self._runs.get_in_session(session_id, run_id)
        if run is None or not run.needs_summary:
            return
        summary = await self._summarizer.summarize(session_id, run_id, run.status)
        async with self._transaction_scope():
            current = await self._runs.get_in_session(session_id, run_id)
            if current is not None and current.needs_summary:
                await self._runs.save(
                    current.with_summary(RunSummary(summary.title, summary.content))
                )

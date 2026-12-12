from collections.abc import Callable

from ....domain.run import RunId, RunRepository
from ....domain.session import (
    SessionId,
    SessionSummaryRepository,
)
from ... import TransactionScope
from ...run import SummarizeRun
from .._session_summarizer import SessionSummarizer

_MAX_RUNS_PER_SUMMARIZATION = 3


class SummarizeSession:
    def __init__(
        self,
        summaries: SessionSummaryRepository,
        runs: RunRepository,
        summarize_run: SummarizeRun,
        summarizer: SessionSummarizer,
        transaction_scope: TransactionScope,
    ) -> None:
        self._summaries = summaries
        self._runs = runs
        self._summarize_run = summarize_run
        self._summarizer = summarizer
        self._transaction_scope = transaction_scope

    async def execute(
        self,
        session_id: SessionId,
        through_run_id: RunId,
        *,
        on_summary_committed: Callable[[RunId | None], None] | None = None,
    ) -> None:
        async with self._transaction_scope():
            previous = await self._summaries.checkpoint(session_id)
            targets = await self._runs.recent_finished_run_ids(
                session_id,
                through_run_id,
                after_run_id=previous.run_id if previous is not None else None,
                limit=_MAX_RUNS_PER_SUMMARIZATION,
            )

        failures: dict[RunId, Exception] = {}
        for run_id in targets:
            try:
                generated = await self._summarize_run.execute(session_id, run_id)
            except Exception as error:
                failures[run_id] = error
                continue
            if generated and on_summary_committed is not None:
                on_summary_committed(run_id)

        for run_id in targets:
            if run_id in failures:
                raise failures[run_id]
            run = await self._runs.get_in_session(session_id, run_id)
            if run is None or run.summary is None:
                return
            content = await self._summarizer.summarize(session_id, previous, run_id)
            async with self._transaction_scope():
                await self._summaries.advance(
                    session_id,
                    run_id,
                    content,
                    after=previous.run_id if previous is not None else None,
                )
                previous = await self._summaries.checkpoint(session_id)
            if previous is None or previous.run_id != run_id:
                return
            if on_summary_committed is not None:
                on_summary_committed(None)

import asyncio
import logging

from ....domain.run import RunId, RunRepository, RunSummary
from ....domain.session import SessionId
from ... import TransactionScope
from ...history import RunHistoryQueryService
from ...session_job import JobControl, JobResult
from .._run_summarizer import RunSummarizer

_logger = logging.getLogger(__name__)
_ATTEMPTS = 2
_RETRY_DELAY_SECONDS = 0.5


class SummarizeRun:
    def __init__(
        self,
        runs: RunRepository,
        history: RunHistoryQueryService,
        summarizer: RunSummarizer,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._history = history
        self._summarizer = summarizer
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: SessionId, run_id: RunId, control: JobControl
    ) -> JobResult:
        if control.cancelled.is_set():
            return JobResult("interrupted" if control.shutting_down else "cancelled")
        operation = asyncio.create_task(self._summarize(session_id, run_id))
        cancelled = asyncio.create_task(control.cancelled.wait())
        try:
            await asyncio.wait(
                (operation, cancelled), return_when=asyncio.FIRST_COMPLETED
            )
            if operation.done():
                return operation.result()
            return JobResult("interrupted" if control.shutting_down else "cancelled")
        finally:
            cancelled.cancel()
            if not operation.done():
                operation.cancel()
            await asyncio.gather(operation, cancelled, return_exceptions=True)

    async def _summarize(self, session_id: SessionId, run_id: RunId) -> JobResult:
        run = await self._runs.get_in_session(session_id, run_id)
        if run is None:
            return JobResult("cancelled")
        if not run.needs_summary:
            return JobResult("completed")
        for attempt in range(_ATTEMPTS):
            try:
                summary = await self._summarizer.summarize(
                    run.id, run.status, self._history.records(run.session_id, run.id)
                )
                break
            except Exception:
                _logger.exception("Could not summarize run %s", run_id.value)
                if attempt + 1 == _ATTEMPTS:
                    return JobResult("failed", "Run summary generation failed.")
                await asyncio.sleep(_RETRY_DELAY_SECONDS)
        else:
            raise AssertionError("Summary attempts exhausted.")

        async with self._transaction_scope():
            current = await self._runs.get_in_session(session_id, run_id)
            if current is None:
                return JobResult("cancelled")
            if current.needs_summary:
                await self._runs.save(
                    current.with_summary(RunSummary(summary.title, summary.content))
                )
        return JobResult("completed")

from collections.abc import AsyncIterator

from agent import Agent
from agent_context import (
    ContextBudget,
    Summarizer,
    Summary,
    SummaryBatch,
)

from ...application.run import (
    RUN_SUMMARY_PURPOSE,
    RunObservationService,
    RunSummarizer,
)
from ...domain.run import RunId, RunStatus, RunSummary
from ...domain.session import SessionId
from ..agent_interface import (
    RunSummaryOutput,
    run_summary_request,
    run_summary_source_header,
)
from ..sqlite import SqliteRunHistory
from ._history import history_records
from ._summary_inference import run_summary_inference

class _RunSummarizer(Summarizer):
    def __init__(
        self,
        run_id: RunId,
        agent: Agent,
        budget: ContextBudget,
        observations: RunObservationService,
    ) -> None:
        super().__init__(budget)
        self._run_id = run_id
        self._agent = agent
        self._observations = observations

    def _measure_input(self, batch: SummaryBatch) -> int:
        content, instructions = run_summary_request(batch)
        return self._budget.estimate(content) + self._budget.estimate(instructions)

    async def _summarize_batch(self, batch: SummaryBatch) -> Summary:
        content, instructions = run_summary_request(batch)
        result = await run_summary_inference(
            self._agent,
            self._observations,
            self._run_id,
            RUN_SUMMARY_PURPOSE,
            content,
            instructions,
            output_type=RunSummaryOutput,
        )
        return Summary(result.title, result.content)


class RunHistorySummarizer(RunSummarizer):
    def __init__(
        self,
        agent: Agent,
        budget: ContextBudget,
        history: SqliteRunHistory,
        observations: RunObservationService,
    ) -> None:
        self._agent = agent
        self._budget = budget
        self._history = history
        self._observations = observations

    async def summarize(
        self, session_id: SessionId, run_id: RunId, status: RunStatus
    ) -> RunSummary:
        summarizer = _RunSummarizer(
            run_id, self._agent, self._budget, self._observations
        )
        summary = await summarizer.summarize(self._records(session_id, run_id, status))
        return RunSummary(summary.title, summary.content)

    async def _records(
        self, session_id: SessionId, run_id: RunId, status: RunStatus
    ) -> AsyncIterator[str]:
        yield run_summary_source_header(run_id.value, status)
        async for record in history_records(
            self._history, session_id, run_id, prefer_tool_summaries=True
        ):
            yield record

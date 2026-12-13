from agent import Agent
from agent_context import (
    Context,
    ContextBudget,
    ContextBuilder,
    ContextSelectionStrategy,
)

from ...application.run import (
    SESSION_SUMMARY_PURPOSE,
    RunObservationService,
)
from ...application.session import SessionSummarizer
from ...domain.run import RunId
from ...domain.session import SessionId, SessionSummary, SessionSummaryCheckpoint
from ..agent_interface import (
    SESSION_SUMMARY_INSTRUCTIONS,
    SESSION_TITLE_INSTRUCTIONS,
    SessionSummaryOutput,
    SessionTitleOutput,
    render_session_summary_input,
)
from ..sqlite import SqliteDatabase, SqliteRunHistory
from ._context_source import SqliteContextSource
from ._summary_inference import run_summary_inference


class SessionHistorySummarizer(SessionSummarizer):
    def __init__(
        self,
        agent: Agent,
        observations: RunObservationService,
        database: SqliteDatabase,
        history: SqliteRunHistory,
        budget: ContextBudget,
    ) -> None:
        self._agent = agent
        self._observations = observations
        self._database = database
        self._history = history
        self._budget = budget
        self._builder = ContextBuilder(ContextSelectionStrategy.DETAIL_FIRST)

    async def suggest_title(
        self,
        session_id: SessionId,
        previous: SessionSummary | None,
        run_id: RunId,
        prompt: str,
    ) -> str:
        source = SqliteContextSource(
            self._database,
            self._history,
            session_id,
            run_id,
            self._budget,
            summaries_only=True,
        )
        content = await self._build_context(
            source,
            previous,
            SESSION_TITLE_INSTRUCTIONS,
            prompt=prompt,
        )
        result = await run_summary_inference(
            self._agent,
            self._observations,
            run_id,
            SESSION_SUMMARY_PURPOSE,
            content,
            SESSION_TITLE_INSTRUCTIONS,
            output_type=SessionTitleOutput,
        )
        return result.title.strip()

    async def summarize(
        self,
        session_id: SessionId,
        previous: SessionSummaryCheckpoint | None,
        run_id: RunId,
    ) -> str:
        source = SqliteContextSource(
            self._database,
            self._history,
            session_id,
            run_id,
            self._budget,
            summaries_only=True,
            current_only=True,
        )
        content = await self._build_context(
            source,
            previous.summary if previous is not None else None,
            SESSION_SUMMARY_INSTRUCTIONS,
        )
        result = await run_summary_inference(
            self._agent,
            self._observations,
            run_id,
            SESSION_SUMMARY_PURPOSE,
            content,
            SESSION_SUMMARY_INSTRUCTIONS,
            output_type=SessionSummaryOutput,
        )
        return result.content

    async def _build_context(
        self,
        source: SqliteContextSource,
        previous: SessionSummary | None,
        instructions: str,
        *,
        prompt: str | None = None,
    ) -> str:
        # Reserve the complete envelope with an empty context. The builder
        # then accounts for selected context entries within the remaining budget.
        reserved = render_session_summary_input(previous, Context(), prompt=prompt)
        context = await self._builder.build(
            source, self._budget, instruction=reserved + instructions
        )
        content = render_session_summary_input(previous, context, prompt=prompt)
        self._budget.require(content + instructions)
        return content

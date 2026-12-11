from collections.abc import Mapping

from agent_context import ContextBudget, ContextBuilder, ContextSelectionStrategy
from agent_context.exceptions import ContextBudgetError

from ...application.run import ContextService
from ...domain.run import ModelProfile, RunId
from ...domain.session import SessionId
from ..sqlite import SqliteDatabase, SqliteRunHistory
from ._context_source import SqliteContextSource


class AgentContextService(ContextService):
    def __init__(
        self,
        database: SqliteDatabase,
        history: SqliteRunHistory,
        budgets: Mapping[ModelProfile, ContextBudget],
        *,
        strategy: ContextSelectionStrategy = ContextSelectionStrategy.OVERVIEW_FIRST,
    ) -> None:
        self._database = database
        self._history = history
        self._budgets = budgets
        self._builder = ContextBuilder(strategy)

    async def build(
        self,
        session_id: SessionId,
        run_id: RunId,
        *,
        instruction: str,
        model_profile: ModelProfile = ModelProfile.MEDIUM,
    ) -> str:
        budget = self._budgets[model_profile]
        source = SqliteContextSource(
            self._database, self._history, session_id, run_id, budget
        )
        try:
            context = await self._builder.build(source, budget, instruction=instruction)
        except ContextBudgetError as error:
            raise ValueError(str(error)) from error
        return context.text

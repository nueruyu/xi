from agent_context import ContextBudget, ContextBuilder, ContextSelectionStrategy
from agent_context.exceptions import ContextBudgetError

from ...application.run import ContextService
from ...domain.run import RunId
from ...domain.session import SessionId
from ..sqlite import SqliteDatabase, SqliteRunHistory
from ._context_source import SqliteContextSource


class AgentContextService(ContextService):
    def __init__(
        self,
        database: SqliteDatabase,
        history: SqliteRunHistory,
        budget: ContextBudget,
        *,
        strategy: ContextSelectionStrategy = ContextSelectionStrategy.OVERVIEW_FIRST,
    ) -> None:
        self._database = database
        self._history = history
        self._budget = budget
        self._builder = ContextBuilder(strategy)

    async def build(
        self, session_id: SessionId, run_id: RunId, *, instruction: str
    ) -> str:
        source = SqliteContextSource(
            self._database, self._history, session_id, run_id, self._budget
        )
        try:
            context = await self._builder.build(
                source, self._budget, instruction=instruction
            )
        except ContextBudgetError as error:
            raise ValueError(str(error)) from error
        return context.text

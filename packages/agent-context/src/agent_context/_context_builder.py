from collections.abc import Sequence

from ._context import Context, ContextEntry
from ._context_budget import ContextBudget


class ContextBuilder:
    def build(
        self,
        entries: Sequence[ContextEntry],
        budget: ContextBudget,
        *,
        instruction: str = "",
    ) -> Context:
        context = Context(tuple(entries))
        budget.require(context.text + instruction)
        return context

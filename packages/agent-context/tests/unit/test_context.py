import pytest
from agent_context import (
    ContextBudget,
    ContextBuilder,
    ContextEntry,
)
from agent_context.exceptions import ContextBudgetError


def test_context_preserves_order_and_references() -> None:
    entries = [ContextEntry("first", "one"), ContextEntry("second", "two")]
    context = ContextBuilder().build(entries, ContextBudget(200, 20))
    assert context.entries == tuple(entries)
    assert context.text.index("first") < context.text.index("second")


def test_budget_rejects_overflow_without_discarding_entries() -> None:
    budget = ContextBudget(100, 20)
    with pytest.raises(ContextBudgetError):
        ContextBuilder().build(
            [ContextEntry("first", "x" * 80)], budget, instruction="new task"
        )
    with pytest.raises(ContextBudgetError):
        ContextBuilder().build([], budget, instruction="\u65e5" * 30)

from collections.abc import Sequence

import pytest
from agent_context import (
    Context,
    ContextBudget,
    ContextBuilder,
    ContextEntry,
    ContextSource,
)
from agent_context.exceptions import ContextBudgetError


def _size(content: str) -> int:
    return len(content.encode("utf-8"))


class _Source(ContextSource):
    def __init__(self, entries: Sequence[ContextEntry]) -> None:
        self._entries = entries
        self.loads: list[tuple[str, str]] = []

    async def list_entries(self) -> Sequence[ContextEntry]:
        return self._entries

    async def load(
        self, reference: str, representation: str, *, max_tokens: int
    ) -> str | None:
        self.loads.append((reference, representation))
        return representation if _size(representation) <= max_tokens else None


async def test_context_preserves_order_and_references() -> None:
    entries = [
        ContextEntry("first", ("one",), priority=1),
        ContextEntry("second", ("two",), priority=2),
    ]
    source = _Source(entries)
    context = await ContextBuilder().build(source, ContextBudget(250, estimator=_size))
    assert [(item.reference, item.content) for item in context.entries] == [
        ("first", "one"),
        ("second", "two"),
    ]
    assert source.loads == [("second", "two"), ("first", "one")]
    assert context.omitted_count == 0
    assert context.text.index("first") < context.text.index("second")


async def test_older_entry_uses_compact_representation_to_keep_recent_detail() -> None:
    entries = [
        ContextEntry("old", ("x" * 300, "Old title", ""), priority=1),
        ContextEntry("recent", ("y" * 100, "Recent title", ""), priority=2),
    ]
    budget = ContextBudget(270, estimator=_size)
    context = await ContextBuilder().build(
        _Source(entries), budget, instruction="Next task"
    )
    assert [(item.reference, item.level) for item in context.entries] == [
        ("old", 1),
        ("recent", 0),
    ]
    assert context.entries[0].content == "Old title"
    assert context.omitted_count == 0
    assert budget.allows(context.text + "Next task")


async def test_builder_selects_reference_before_omitting_an_optional_entry() -> None:
    entries = [
        ContextEntry("old", ("x" * 300, "y" * 100, "")),
        ContextEntry("recent", ("z" * 300, "Recent", ""), priority=1),
    ]
    context = await ContextBuilder().build(
        _Source(entries), ContextBudget(155, estimator=_size)
    )
    assert [(item.reference, item.content, item.level) for item in context.entries] == [
        ("old", "", 2),
        ("recent", "Recent", 1),
    ]
    source = _Source(entries)
    tiny = await ContextBuilder().build(source, ContextBudget(12, estimator=_size))
    assert tiny.entries == ()
    assert tiny.omitted_count == 2
    assert tiny.text == ""
    assert source.loads == []


async def test_required_minimum_is_reserved_before_optional_detail() -> None:
    entries = [
        ContextEntry("constraint", ("x" * 200, "Keep tests"), required=True),
        ContextEntry("recent", ("y" * 200, "Recent"), priority=10),
    ]
    budget = ContextBudget(180, estimator=_size)
    context = await ContextBuilder().build(_Source(entries), budget, instruction="Next")
    assert [(item.reference, item.content) for item in context.entries] == [
        ("constraint", "Keep tests"),
        ("recent", "Recent"),
    ]
    assert budget.allows(context.text + "Next")


async def test_only_required_overflow_is_an_error() -> None:
    budget = ContextBudget(100, 20, estimator=_size)
    builder = ContextBuilder()
    optional = ContextEntry("first", ("x" * 80,))
    assert (
        await builder.build(_Source([optional]), budget, instruction="new task")
        == Context(omitted_count=1)
    )
    required = ContextEntry("first", ("x" * 80,), required=True)
    with pytest.raises(ContextBudgetError):
        await builder.build(_Source([required]), budget, instruction="new task")
    with pytest.raises(ContextBudgetError):
        await builder.build(_Source([]), budget, instruction="\u65e5" * 30)


def test_default_budget_estimates_tokens_and_accepts_custom_estimator() -> None:
    assert ContextBudget(100).estimate("abcdefg") == 3
    assert ContextBudget(100, estimator=_size).estimate("abcdefg") == 7

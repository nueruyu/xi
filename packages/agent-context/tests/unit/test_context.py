from collections.abc import Sequence

import pytest
from agent_context import (
    Context,
    ContextBudget,
    ContextBuilder,
    ContextEntry,
    ContextSelectionStrategy,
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


@pytest.mark.parametrize("strategy", list(ContextSelectionStrategy))
async def test_context_preserves_order_and_references(
    strategy: ContextSelectionStrategy,
) -> None:
    entries = [
        ContextEntry("first", ("one",), priority=1),
        ContextEntry("second", ("two",), priority=2),
    ]
    source = _Source(entries)
    context = await ContextBuilder(strategy).build(
        source, ContextBudget(250, estimator=_size)
    )
    assert [(item.reference, item.content) for item in context.entries] == [
        ("first", "one"),
        ("second", "two"),
    ]
    assert source.loads == [("second", "two"), ("first", "one")]
    assert context.omitted_count == 0
    assert context.text.index("first") < context.text.index("second")


@pytest.mark.parametrize("strategy", list(ContextSelectionStrategy))
async def test_older_entry_uses_compact_representation_to_keep_recent_detail(
    strategy: ContextSelectionStrategy,
) -> None:
    entries = [
        ContextEntry("old", ("x" * 300, "Old title", ""), priority=1),
        ContextEntry("recent", ("y" * 100, "Recent title", ""), priority=2),
    ]
    budget = ContextBudget(270, estimator=_size)
    context = await ContextBuilder(strategy).build(
        _Source(entries), budget, instruction="Next task"
    )
    assert [(item.reference, item.level) for item in context.entries] == [
        ("old", 1),
        ("recent", 0),
    ]
    assert context.entries[0].content == "Old title"
    assert context.omitted_count == 0
    assert budget.allows(context.text + "Next task")


@pytest.mark.parametrize("strategy", list(ContextSelectionStrategy))
async def test_builder_selects_reference_before_omitting_an_optional_entry(
    strategy: ContextSelectionStrategy,
) -> None:
    entries = [
        ContextEntry("old", ("x" * 300, "y" * 100, "")),
        ContextEntry("recent", ("z" * 300, "Recent", ""), priority=1),
    ]
    context = await ContextBuilder(strategy).build(
        _Source(entries), ContextBudget(155, estimator=_size)
    )
    assert [(item.reference, item.content, item.level) for item in context.entries] == [
        ("old", "", 2),
        ("recent", "Recent", 1),
    ]
    source = _Source(entries)
    tiny = await ContextBuilder(strategy).build(
        source, ContextBudget(12, estimator=_size)
    )
    assert tiny.entries == ()
    assert tiny.omitted_count == 2
    assert tiny.text == ""
    assert source.loads == []


@pytest.mark.parametrize("strategy", list(ContextSelectionStrategy))
async def test_required_minimum_is_reserved_before_optional_detail(
    strategy: ContextSelectionStrategy,
) -> None:
    entries = [
        ContextEntry("constraint", ("x" * 200, "Keep tests"), required=True),
        ContextEntry("recent", ("y" * 200, "Recent"), priority=10),
    ]
    budget = ContextBudget(180, estimator=_size)
    context = await ContextBuilder(strategy).build(
        _Source(entries), budget, instruction="Next"
    )
    assert [(item.reference, item.content) for item in context.entries] == [
        ("constraint", "Keep tests"),
        ("recent", "Recent"),
    ]
    assert budget.allows(context.text + "Next")


@pytest.mark.parametrize("strategy", list(ContextSelectionStrategy))
async def test_only_required_overflow_is_an_error(
    strategy: ContextSelectionStrategy,
) -> None:
    budget = ContextBudget(100, 20, estimator=_size)
    builder = ContextBuilder(strategy)
    optional = ContextEntry("first", ("x" * 80,))
    assert await builder.build(
        _Source([optional]), budget, instruction="new task"
    ) == Context(omitted_count=1)
    required = ContextEntry("first", ("x" * 80,), required=True)
    with pytest.raises(ContextBudgetError):
        await builder.build(_Source([required]), budget, instruction="new task")
    with pytest.raises(ContextBudgetError):
        await builder.build(_Source([]), budget, instruction="\u65e5" * 30)


def test_default_budget_estimates_tokens_and_accepts_custom_estimator() -> None:
    assert ContextBudget(100).estimate("abcdefg") == 3
    assert ContextBudget(100, estimator=_size).estimate("abcdefg") == 7


async def test_overview_first_is_default_and_preserves_more_titles() -> None:
    entries = [
        ContextEntry("old", ("x" * 300, "Old title", ""), priority=1),
        ContextEntry("middle", ("y" * 300, "Middle title", ""), priority=2),
        ContextEntry("recent", ("z" * 190, "Recent title", ""), priority=3),
    ]
    budget = ContextBudget(280, estimator=_size)
    detail = await ContextBuilder(ContextSelectionStrategy.DETAIL_FIRST).build(
        _Source(entries), budget
    )
    overview = await ContextBuilder().build(_Source(entries), budget)
    assert [(entry.reference, entry.level) for entry in detail.entries] == [
        ("recent", 0),
    ]
    assert detail.omitted_count == 2
    assert [
        (entry.reference, entry.content, entry.level) for entry in overview.entries
    ] == [
        ("old", "Old title", 1),
        ("middle", "Middle title", 1),
        ("recent", "Recent title", 1),
    ]
    assert overview.omitted_count == 0
    assert budget.allows(detail.text)
    assert budget.allows(overview.text)


async def test_overview_first_expands_by_priority_after_compact_forms() -> None:
    entries = [
        ContextEntry("old", ("x" * 100, "Old title", ""), priority=1),
        ContextEntry("middle", ("y" * 100, "Middle title", ""), priority=2),
        ContextEntry("recent", ("z" * 100, "Recent title", ""), priority=3),
    ]
    source = _Source(entries)
    budget = ContextBudget(330, estimator=_size)
    context = await ContextBuilder().build(source, budget)
    assert source.loads[:6] == [
        ("recent", ""),
        ("middle", ""),
        ("old", ""),
        ("recent", "Recent title"),
        ("middle", "Middle title"),
        ("old", "Old title"),
    ]
    assert [(entry.reference, entry.level) for entry in context.entries] == [
        ("old", 1),
        ("middle", 1),
        ("recent", 0),
    ]
    assert context.omitted_count == 0
    assert budget.allows(context.text)


async def test_overview_first_keeps_required_entries_and_omits_optional_ones() -> None:
    entries = [
        ContextEntry("required", ("Keep tests",), required=True),
        ContextEntry("old", ("Old title", ""), priority=1),
        ContextEntry("recent", ("Recent title", ""), priority=2),
    ]
    budget = ContextBudget(155, estimator=_size)
    context = await ContextBuilder().build(_Source(entries), budget)
    assert [(entry.reference, entry.content) for entry in context.entries] == [
        ("required", "Keep tests"),
        ("recent", ""),
    ]
    assert context.omitted_count == 1
    assert budget.allows(context.text)

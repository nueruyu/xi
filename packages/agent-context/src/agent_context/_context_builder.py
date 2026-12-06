from enum import StrEnum

from ._context import Context, ContextEntry, SelectedContextEntry
from ._context_budget import ContextBudget
from ._context_source import ContextSource
from .exceptions import ContextBudgetError


class ContextSelectionStrategy(StrEnum):
    DETAIL_FIRST = "detail_first"
    OVERVIEW_FIRST = "overview_first"


class ContextBuilder:
    def __init__(
        self,
        strategy: ContextSelectionStrategy = ContextSelectionStrategy.OVERVIEW_FIRST,
    ) -> None:
        self._strategy = strategy

    async def build(
        self,
        source: ContextSource,
        budget: ContextBudget,
        *,
        instruction: str = "",
    ) -> Context:
        budget.require(instruction)
        entries = await source.list_entries()
        selected: dict[int, SelectedContextEntry] = {}

        def context() -> Context:
            return Context(
                tuple(selected[index] for index in sorted(selected)),
                omitted_count=len(entries) - len(selected),
            )

        async def select(index: int, entry: ContextEntry, level: int) -> bool:
            previous = selected.pop(index, None)
            # Reserve the serialized entry's metadata before loading its content.
            selected[index] = SelectedContextEntry(entry.reference, "", level)
            available = budget.available_tokens - budget.estimate(
                context().text + instruction
            )
            if available >= 0:
                content = await source.load(
                    entry.reference, entry.representations[level], max_tokens=available
                )
                if content is not None:
                    selected[index] = SelectedContextEntry(
                        entry.reference, content, level
                    )
                    if budget.allows(context().text + instruction):
                        return True
            if previous is None:
                selected.pop(index)
            else:
                selected[index] = previous
            return False

        for index, entry in enumerate(entries):
            if entry.required and not await select(
                index, entry, len(entry.representations) - 1
            ):
                raise ContextBudgetError(
                    f"Required context entry {entry.reference!r} does not fit."
                )

        order = sorted(range(len(entries)), key=lambda i: -entries[i].priority)
        candidates = [
            (index, level)
            for index in order
            for level in range(len(entries[index].representations))
        ]
        if self._strategy == ContextSelectionStrategy.OVERVIEW_FIRST:
            # Stable ordering: compact forms across all entries before upgrades.
            candidates.sort(
                key=lambda item: len(entries[item[0]].representations) - 1 - item[1]
            )

        for index, level in candidates:
            previous = selected.get(index)
            if previous is None or level < previous.level:
                await select(index, entries[index], level)
        return context()

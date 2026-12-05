from collections.abc import Sequence

from ._context import Context, ContextEntry, SelectedContextEntry
from ._context_budget import ContextBudget


class ContextBuilder:
    def build(
        self,
        entries: Sequence[ContextEntry],
        budget: ContextBudget,
        *,
        instruction: str = "",
    ) -> Context:
        selected: dict[int, SelectedContextEntry] = {}

        def context() -> Context:
            return Context(
                tuple(selected[index] for index in sorted(selected)),
                omitted_count=len(entries) - len(selected),
            )

        # Reserve the minimum acceptable form of every required entry first.
        for index, entry in enumerate(entries):
            if entry.required:
                selected[index] = SelectedContextEntry(
                    entry.reference,
                    entry.representations[-1],
                    len(entry.representations) - 1,
                )
        budget.require(context().text + instruction)

        # Prefer detail in higher-priority entries, even when that means omitting
        # lower-priority references. Selection does not change presentation order.
        order = sorted(range(len(entries)), key=lambda i: -entries[i].priority)
        for index in order:
            entry = entries[index]
            previous = selected.get(index)
            levels = (
                previous.level if previous is not None else len(entry.representations)
            )
            for level, content in enumerate(entry.representations[:levels]):
                selected[index] = SelectedContextEntry(entry.reference, content, level)
                if budget.allows(context().text + instruction):
                    break
            else:
                if previous is None:
                    selected.pop(index, None)
                else:
                    selected[index] = previous
        return context()

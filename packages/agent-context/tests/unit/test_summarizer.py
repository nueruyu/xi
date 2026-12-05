import json
from collections.abc import AsyncIterator
from typing import cast

import pytest
from agent_context import ContextBudget, Summarizer, Summary
from agent_context.exceptions import ContextBudgetError


async def test_long_source_is_processed_in_bounded_batches() -> None:
    budget = ContextBudget(800, 80)
    seen: list[str] = []
    previous_values: list[object] = []

    async def infer(content: str, instructions: str) -> Summary:
        budget.require(content + instructions)
        data = cast(dict[str, object], json.loads(content))
        previous_values.append(data["previous_summary"])
        seen.extend(cast(list[str], data["source_records"]))
        return Summary("Title", "Running summary")

    async def records() -> AsyncIterator[str]:
        for index in range(10):
            yield f"record {index}: " + "x" * 120

    summary = await Summarizer(infer, budget, max_summary_bytes=40).summarize(
        records(), "Preserve references."
    )
    assert summary == Summary("Title", "Running summary")
    assert seen == [record async for record in records()]
    assert len(previous_values) > 1
    assert previous_values[0] is None
    assert all(
        previous == {"title": "Title", "content": "Running summary"}
        for previous in previous_values[1:]
    )


async def test_oversized_summary_is_not_silently_truncated() -> None:
    async def infer(content: str, instructions: str) -> Summary:
        return Summary("Title", "x" * 100)

    summarizer = Summarizer(infer, ContextBudget(1000), max_summary_bytes=30)
    with pytest.raises(ContextBudgetError):
        await summarizer.summarize("source", "Summarize.")

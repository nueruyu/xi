import json
from collections.abc import AsyncIterator
from typing import cast

import pytest
from agent_context import ContextBudget, ContextBudgetError, Summarizer


async def test_long_source_is_processed_in_bounded_batches() -> None:
    budget = ContextBudget(800, 80)
    seen: list[str] = []
    previous_values: list[str] = []

    async def infer(content: str, instructions: str) -> str:
        budget.require(content + instructions)
        data = cast(dict[str, object], json.loads(content))
        previous_values.append(str(data["previous_summary"]))
        seen.extend(cast(list[str], data["source_records"]))
        return "Running summary"

    async def records() -> AsyncIterator[str]:
        for index in range(10):
            yield f"record {index}: " + "x" * 120

    summary = await Summarizer(infer, budget, max_summary_bytes=40).summarize(
        records(), "Preserve references."
    )
    assert summary.content == "Running summary"
    assert seen == [record async for record in records()]
    assert len(previous_values) > 1
    assert previous_values[0] == ""
    assert set(previous_values[1:]) == {"Running summary"}


async def test_oversized_summary_is_not_silently_truncated() -> None:
    async def infer(content: str, instructions: str) -> str:
        return "x" * 100

    summarizer = Summarizer(infer, ContextBudget(1000), max_summary_bytes=30)
    with pytest.raises(ContextBudgetError):
        await summarizer.summarize("source", "Summarize.")

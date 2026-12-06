import json
from collections.abc import AsyncIterator
from dataclasses import asdict

import pytest
from agent_context import ContextBudget, Summarizer, Summary, SummaryBatch
from agent_context.exceptions import ContextBudgetError


def _measure(batch: SummaryBatch) -> int:
    return len(json.dumps(asdict(batch)).encode("utf-8"))


async def test_long_source_is_processed_in_bounded_batches() -> None:
    budget = ContextBudget(800, 80)
    seen: list[str] = []
    previous_values: list[Summary | None] = []

    async def infer(batch: SummaryBatch) -> Summary:
        budget.require_tokens(_measure(batch))
        previous_values.append(batch.previous_summary)
        seen.extend(batch.records)
        assert batch.max_summary_bytes == 40
        return Summary("Title", "Running summary")

    async def records() -> AsyncIterator[str]:
        for index in range(10):
            yield f"record {index}: " + "x" * 120

    summary = await Summarizer(
        infer, budget, measure_input=_measure, max_summary_bytes=40
    ).summarize(records())
    assert summary == Summary("Title", "Running summary")
    assert seen == [record async for record in records()]
    assert len(previous_values) > 1
    assert previous_values[0] is None
    assert all(previous == summary for previous in previous_values[1:])


async def test_oversized_summary_is_not_silently_truncated() -> None:
    async def infer(batch: SummaryBatch) -> Summary:
        return Summary("Title", "x" * 100)

    summarizer = Summarizer(
        infer, ContextBudget(1000), measure_input=_measure, max_summary_bytes=30
    )
    with pytest.raises(ContextBudgetError):
        await summarizer.summarize("source")


async def test_oversized_record_does_not_call_inference() -> None:
    async def infer(batch: SummaryBatch) -> Summary:
        raise AssertionError("The source does not fit.")

    summarizer = Summarizer(infer, ContextBudget(200), measure_input=_measure)
    with pytest.raises(ContextBudgetError):
        await summarizer.summarize("x" * 200)

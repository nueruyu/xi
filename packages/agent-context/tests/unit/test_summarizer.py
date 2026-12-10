import json
from collections.abc import AsyncIterator
from dataclasses import asdict

import pytest
from agent_context import ContextBudget, Summarizer, Summary, SummaryBatch
from agent_context.exceptions import ContextBudgetError


class _MeasuredSummarizer(Summarizer):
    def _measure_input(self, batch: SummaryBatch) -> int:
        return len(json.dumps(asdict(batch)).encode("utf-8"))


async def test_long_source_is_processed_in_bounded_batches() -> None:
    budget = ContextBudget(800, 80)
    seen: list[str] = []
    previous_values: list[Summary | None] = []

    class LocalSummarizer(_MeasuredSummarizer):
        async def _summarize_batch(self, batch: SummaryBatch) -> Summary:
            budget.require_tokens(self._measure_input(batch))
            previous_values.append(batch.previous_summary)
            seen.extend(batch.records)
            assert batch.max_summary_bytes == 40
            return Summary("Title", "Running summary")

    async def records() -> AsyncIterator[str]:
        for index in range(10):
            yield f"record {index}: " + "x" * 120

    summarizer = LocalSummarizer(budget, max_summary_bytes=40)
    summary = await summarizer.summarize(records())
    assert summary == Summary("Title", "Running summary")
    assert seen == [record async for record in records()]
    assert len(previous_values) > 1
    assert previous_values[0] is None
    assert all(previous == summary for previous in previous_values[1:])


async def test_oversized_summary_is_retried_with_a_smaller_limit() -> None:
    limits: list[int] = []

    class LocalSummarizer(_MeasuredSummarizer):
        async def _summarize_batch(self, batch: SummaryBatch) -> Summary:
            limits.append(batch.max_summary_bytes)
            content = "あ" * (11 if len(limits) == 1 else 5)
            return Summary("Title", content)

    summarizer = LocalSummarizer(ContextBudget(1000), max_summary_bytes=30)
    summary = await summarizer.summarize("source")
    assert summary.content == "あ" * 5
    assert limits == [30, 15]


async def test_repeatedly_oversized_summary_is_rejected_without_truncation() -> None:
    calls = 0

    class LocalSummarizer(_MeasuredSummarizer):
        async def _summarize_batch(self, batch: SummaryBatch) -> Summary:
            nonlocal calls
            calls += 1
            return Summary("Title", "x" * 100)

    summarizer = LocalSummarizer(ContextBudget(1000), max_summary_bytes=30)
    with pytest.raises(ContextBudgetError):
        await summarizer.summarize("source")
    assert calls == 2


async def test_oversized_record_does_not_call_inference() -> None:
    class LocalSummarizer(_MeasuredSummarizer):
        async def _summarize_batch(self, batch: SummaryBatch) -> Summary:
            raise AssertionError("The source does not fit.")

    summarizer = LocalSummarizer(ContextBudget(200))
    with pytest.raises(ContextBudgetError):
        await summarizer.summarize("x" * 200)

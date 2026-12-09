from abc import ABC, abstractmethod
from collections.abc import AsyncIterable, Sequence

from ._context_budget import ContextBudget
from ._summary import Summary, SummaryBatch
from .exceptions import ContextBudgetError

DEFAULT_SUMMARY_BYTES = 4096
_MAX_TITLE_CHARS = 120


class SummaryInference(ABC):
    @abstractmethod
    async def infer(self, batch: SummaryBatch) -> Summary: ...

    @abstractmethod
    def measure_input(self, batch: SummaryBatch) -> int: ...


class Summarizer:
    """Batch source records without owning a model prompt or its encoding."""

    def __init__(
        self,
        inference: SummaryInference,
        budget: ContextBudget,
        *,
        max_summary_bytes: int = DEFAULT_SUMMARY_BYTES,
    ) -> None:
        if max_summary_bytes <= 0:
            raise ValueError("The summary size must be positive.")
        self._inference = inference
        self._budget = budget
        self._max_summary_bytes = max_summary_bytes

    async def summarize(self, content: str | AsyncIterable[str]) -> Summary:
        previous: Summary | None = None
        records: list[str] = []

        async def consume(part: str) -> None:
            nonlocal previous
            candidate = self._batch(previous, [*records, part])
            if self._inference.measure_input(candidate) > self._budget.available_tokens:
                if not records:
                    raise ContextBudgetError(
                        "A source record exceeds the summary budget."
                    )
                previous = await self._generate(self._batch(previous, records))
                records.clear()
                candidate = self._batch(previous, [part])
            self._budget.require_tokens(self._inference.measure_input(candidate))
            records.append(part)

        if isinstance(content, str):
            await consume(content)
        else:
            async for part in content:
                await consume(part)
        if records:
            previous = await self._generate(self._batch(previous, records))
        if previous is None:
            raise ValueError("No source records to summarize.")
        return previous

    def _batch(self, previous: Summary | None, records: Sequence[str]) -> SummaryBatch:
        return SummaryBatch(
            previous, tuple(records), self._max_summary_bytes, _MAX_TITLE_CHARS
        )

    async def _generate(self, batch: SummaryBatch) -> Summary:
        self._budget.require_tokens(self._inference.measure_input(batch))
        result = await self._inference.infer(batch)
        if (
            len(result.title) > batch.max_title_chars
            or len(result.title.splitlines()) != 1
        ):
            raise ValueError("The generated summary title is invalid.")
        if len(result.content.encode("utf-8")) > batch.max_summary_bytes:
            raise ContextBudgetError("The generated summary exceeds its size limit.")
        return result

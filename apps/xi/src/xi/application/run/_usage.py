from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Decimal

from ...domain.run import RunStatus


@dataclass(frozen=True, slots=True)
class ModelUsage:
    """Cumulative model inference usage for one run, or a sum of recorded runs."""

    requests: int
    tool_calls: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    reasoning_tokens: int
    cost_usd: Decimal | None
    unmeasured_requests: int = 0
    peak_context_window_used: float | None = None
    history_tokens_estimate: int | None = None

    @classmethod
    def total(cls, items: list["ModelUsage"], *, missing_runs: int = 0) -> "ModelUsage":
        prices = [item.cost_usd for item in items if item.cost_usd is not None]
        history_estimates = [
            item.history_tokens_estimate
            for item in items
            if item.history_tokens_estimate is not None
        ]
        return cls(
            sum(item.requests for item in items),
            sum(item.tool_calls for item in items),
            sum(item.input_tokens for item in items),
            sum(item.output_tokens for item in items),
            sum(item.cache_read_tokens for item in items),
            sum(item.cache_write_tokens for item in items),
            sum(item.reasoning_tokens for item in items),
            sum(prices, Decimal(0))
            if not missing_runs and len(prices) == len(items)
            else None,
            sum(item.unmeasured_requests for item in items),
            max(
                (
                    item.peak_context_window_used
                    for item in items
                    if item.peak_context_window_used is not None
                ),
                default=None,
            ),
            history_estimates[-1] if history_estimates else None,
        )


@dataclass(frozen=True, slots=True)
class RunUsage:
    execution: ModelUsage | None
    summarization: ModelUsage | None = None

    @property
    def total(self) -> ModelUsage | None:
        if self.summarization is None:
            return self.execution
        items = [item for item in (self.execution, self.summarization) if item]
        total = ModelUsage.total(items, missing_runs=int(self.execution is None))
        return replace(
            total,
            peak_context_window_used=(
                self.execution.peak_context_window_used if self.execution else None
            ),
            history_tokens_estimate=(
                self.execution.history_tokens_estimate if self.execution else None
            ),
        )


@dataclass(frozen=True, slots=True)
class SessionUsage:
    recorded: ModelUsage | None
    missing_runs: int
    summary_usage: ModelUsage | None = None

    @classmethod
    def from_runs(
        cls, runs: Iterable[tuple[RunStatus, RunUsage | None]]
    ) -> "SessionUsage | None":
        measured: list[ModelUsage] = []
        summaries: list[ModelUsage] = []
        missing = 0
        for status, usage in runs:
            if usage is not None:
                total = usage.total
                if total is not None:
                    measured.append(total)
                if usage.summarization is not None:
                    summaries.append(usage.summarization)
            if (
                (usage is None or usage.execution is None)
                and status not in ("queued", "cancelled")
            ):
                missing += 1
        if not measured and not missing:
            return None
        return cls(
            ModelUsage.total(measured, missing_runs=missing) if measured else None,
            missing,
            ModelUsage.total(summaries) if summaries else None,
        )

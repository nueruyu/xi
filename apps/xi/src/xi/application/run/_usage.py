from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Final

from ...domain.run import RunStatus

EXECUTION_PURPOSE: Final = "execution"
RUN_SUMMARY_PURPOSE: Final = "run_summary"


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
    cost_incomplete: bool = False
    usage_incomplete: bool = False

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
            sum(prices, Decimal(0)) if prices else None,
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
            cost_incomplete=bool(missing_runs)
            or any(item.cost_incomplete or item.cost_usd is None for item in items),
            usage_incomplete=bool(missing_runs)
            or any(item.usage_incomplete or item.unmeasured_requests for item in items),
        )


@dataclass(frozen=True, slots=True)
class InferenceUsage:
    """A cumulative observation for one logical inference invocation."""

    inference_id: str
    purpose: str
    usage: ModelUsage


@dataclass(frozen=True, slots=True)
class RunUsage:
    by_purpose: dict[str, ModelUsage]

    @classmethod
    def from_inferences(cls, items: Iterable[InferenceUsage]) -> "RunUsage":
        return cls(_aggregate_by_purpose((item.purpose, item.usage) for item in items))

    @property
    def total(self) -> ModelUsage | None:
        if not self.by_purpose:
            return None
        execution = self.by_purpose.get(EXECUTION_PURPOSE)
        total = ModelUsage.total(
            list(self.by_purpose.values()), missing_runs=int(execution is None)
        )
        return replace(
            total,
            peak_context_window_used=(
                execution.peak_context_window_used if execution else None
            ),
            history_tokens_estimate=(
                execution.history_tokens_estimate if execution else None
            ),
        )


def _aggregate_by_purpose(
    items: Iterable[tuple[str, ModelUsage]],
) -> dict[str, ModelUsage]:
    grouped: dict[str, list[ModelUsage]] = {}
    for purpose, usage in items:
        grouped.setdefault(purpose, []).append(usage)
    return {purpose: ModelUsage.total(values) for purpose, values in grouped.items()}


@dataclass(frozen=True, slots=True)
class SessionUsage:
    recorded: ModelUsage | None
    missing_runs: int
    usage_by_purpose: dict[str, ModelUsage] = field(
        default_factory=dict[str, ModelUsage]
    )

    @classmethod
    def from_runs(
        cls, runs: Iterable[tuple[RunStatus, RunUsage | None]]
    ) -> "SessionUsage | None":
        measured: list[ModelUsage] = []
        purposes: list[tuple[str, ModelUsage]] = []
        missing = 0
        for status, usage in runs:
            if usage is not None:
                total = usage.total
                if total is not None:
                    measured.append(total)
                purposes.extend(usage.by_purpose.items())
            lacks_execution = usage is None or EXECUTION_PURPOSE not in usage.by_purpose
            if lacks_execution and status not in ("queued", "cancelled"):
                missing += 1
        if not measured and not missing:
            return None
        by_purpose = _aggregate_by_purpose(purposes)
        if missing and EXECUTION_PURPOSE in by_purpose:
            by_purpose[EXECUTION_PURPOSE] = replace(
                by_purpose[EXECUTION_PURPOSE],
                cost_incomplete=True,
                usage_incomplete=True,
            )
        return cls(
            ModelUsage.total(measured, missing_runs=missing) if measured else None,
            missing,
            by_purpose,
        )

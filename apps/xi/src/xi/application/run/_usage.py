from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Final

from ...domain.run import RunStatus
from ._metrics import AgentMetrics

EXECUTION_PURPOSE: Final = "execution"
RUN_SUMMARY_PURPOSE: Final = "run_summary"
SESSION_SUMMARY_PURPOSE: Final = "session_summary"


@dataclass(frozen=True, slots=True)
class ModelUsage:
    """Cumulative measured model consumption."""

    requests: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    reasoning_tokens: int
    cost_usd: Decimal | None
    unmeasured_requests: int = 0
    cost_incomplete: bool = False
    usage_incomplete: bool = False

    @classmethod
    def total(cls, items: list["ModelUsage"]) -> "ModelUsage":
        prices = [item.cost_usd for item in items if item.cost_usd is not None]
        return cls(
            sum(item.requests for item in items),
            sum(item.input_tokens for item in items),
            sum(item.output_tokens for item in items),
            sum(item.cache_read_tokens for item in items),
            sum(item.cache_write_tokens for item in items),
            sum(item.reasoning_tokens for item in items),
            sum(prices, Decimal(0)) if prices else None,
            sum(item.unmeasured_requests for item in items),
            cost_incomplete=any(
                item.cost_incomplete or item.cost_usd is None for item in items
            ),
            usage_incomplete=any(
                item.usage_incomplete or item.unmeasured_requests for item in items
            ),
        )


@dataclass(frozen=True, slots=True)
class InferenceUsageRecord:
    """A cumulative observation for one logical inference invocation."""

    inference_id: str
    purpose: str
    usage: ModelUsage


@dataclass(frozen=True, slots=True)
class UsageBreakdown:
    total: ModelUsage
    by_purpose: dict[str, ModelUsage]

    @classmethod
    def aggregate(
        cls,
        items: Iterable[tuple[str, ModelUsage]],
        *,
        incomplete_purposes: Collection[str] = (),
    ) -> "UsageBreakdown | None":
        grouped: dict[str, list[ModelUsage]] = {}
        for purpose, usage in items:
            grouped.setdefault(purpose, []).append(usage)
        if not grouped:
            return None
        by_purpose = {
            purpose: ModelUsage.total(values) for purpose, values in grouped.items()
        }
        for purpose in incomplete_purposes:
            if purpose in by_purpose:
                by_purpose[purpose] = replace(
                    by_purpose[purpose], cost_incomplete=True, usage_incomplete=True
                )
        total = ModelUsage.total(list(by_purpose.values()))
        if incomplete_purposes:
            total = replace(total, cost_incomplete=True, usage_incomplete=True)
        return cls(total, by_purpose)

    @classmethod
    def for_run(
        cls, records: Iterable[InferenceUsageRecord], status: RunStatus
    ) -> "UsageBreakdown | None":
        items = [(record.purpose, record.usage) for record in records]
        incomplete = (
            (EXECUTION_PURPOSE,) if _missing_execution(status, dict(items)) else ()
        )
        return cls.aggregate(items, incomplete_purposes=incomplete)


def _missing_execution(status: RunStatus, by_purpose: dict[str, ModelUsage]) -> bool:
    return status not in ("queued", "cancelled") and EXECUTION_PURPOSE not in by_purpose


@dataclass(frozen=True, slots=True)
class SessionUsage:
    recorded: UsageBreakdown | None
    missing_runs: int
    metrics: AgentMetrics | None = None

    @classmethod
    def from_runs(
        cls,
        runs: Iterable[tuple[RunStatus, UsageBreakdown | None, AgentMetrics | None]],
    ) -> "SessionUsage | None":
        purposes: list[tuple[str, ModelUsage]] = []
        metrics: list[AgentMetrics] = []
        missing = 0
        for status, usage, run_metrics in runs:
            by_purpose = usage.by_purpose if usage is not None else {}
            purposes.extend(by_purpose.items())
            if run_metrics is not None:
                metrics.append(run_metrics)
            if _missing_execution(status, by_purpose):
                missing += 1
        if not purposes and not metrics and not missing:
            return None
        return cls(
            UsageBreakdown.aggregate(
                purposes,
                incomplete_purposes=(EXECUTION_PURPOSE,) if missing else (),
            ),
            missing,
            AgentMetrics.total(metrics) if metrics else None,
        )

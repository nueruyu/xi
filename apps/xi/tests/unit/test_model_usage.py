from dataclasses import replace
from decimal import Decimal

from xi.application.run import (
    EXECUTION_PURPOSE,
    RUN_SUMMARY_PURPOSE,
    AgentMetrics,
    InferenceUsageRecord,
    ModelUsage,
    SessionUsage,
    UsageBreakdown,
)


def _execution(usage: ModelUsage) -> UsageBreakdown:
    return UsageBreakdown(usage, {EXECUTION_PURPOSE: usage})


def test_session_usage_distinguishes_unknown_zero_and_partial_cost() -> None:
    usage = ModelUsage(2, 40, 8, 12, 3, 4, Decimal("0.00000003"))
    execution = _execution(usage)
    assert (
        SessionUsage.from_runs([("queued", None, None), ("cancelled", None, None)])
        is None
    )
    assert SessionUsage.from_runs([("completed", None, None)]) == SessionUsage(None, 1)
    result = SessionUsage.from_runs(
        [("failed", execution, None), ("running", execution, None)]
    )
    total = ModelUsage(4, 80, 16, 24, 6, 8, Decimal("0.00000006"))
    assert result == SessionUsage(_execution(total), 0)
    free = replace(usage, cost_usd=Decimal(0))
    assert SessionUsage.from_runs(
        [("completed", _execution(free), None)]
    ) == SessionUsage(_execution(free), 0)
    unpriced = replace(usage, cost_usd=None)
    missing = SessionUsage.from_runs(
        [("completed", execution, None), ("interrupted", None, None)]
    )
    partial = replace(usage, cost_incomplete=True, usage_incomplete=True)
    assert missing == SessionUsage(_execution(partial), 1)
    mixed = SessionUsage.from_runs(
        [("failed", _execution(unpriced), None), ("stopped", execution, None)]
    )
    assert mixed and mixed.recorded
    assert mixed.recorded.total.cost_usd == usage.cost_usd
    assert mixed.recorded.total.cost_incomplete
    assert not mixed.recorded.total.usage_incomplete
    assert ModelUsage.total([unpriced]).cost_usd is None


def test_agent_metrics_keep_peak_and_latest_history_without_model_usage() -> None:
    first = AgentMetrics(2, 0.25, 300)
    second = AgentMetrics(1, 0.6, 250)
    result = SessionUsage.from_runs(
        [("completed", None, first), ("completed", None, second)]
    )
    assert result == SessionUsage(None, 2, AgentMetrics(3, 0.6, 250))


def test_run_and_session_share_purpose_aggregation() -> None:
    execution = ModelUsage(2, 40, 10, 0, 0, 0, Decimal("0.04"))
    summary = ModelUsage(3, 20, 5, 0, 0, 0, Decimal("0.01"))
    routing = ModelUsage(1, 4, 1, 0, 0, 0, None)
    usage = UsageBreakdown.for_run(
        [
            InferenceUsageRecord("r", EXECUTION_PURPOSE, execution),
            InferenceUsageRecord("a", RUN_SUMMARY_PURPOSE, summary),
            InferenceUsageRecord("b", RUN_SUMMARY_PURPOSE, summary),
            InferenceUsageRecord("c", "routing", routing),
        ],
        "completed",
    )
    assert usage is not None
    total = usage.total
    assert total.requests == 9
    assert total.input_tokens == 84
    assert total.output_tokens == 21
    assert total.cost_usd == Decimal("0.06")
    assert total.cost_incomplete
    assert not total.usage_incomplete
    assert usage.by_purpose == {
        EXECUTION_PURPOSE: execution,
        RUN_SUMMARY_PURPOSE: ModelUsage(6, 40, 10, 0, 0, 0, Decimal("0.02")),
        "routing": replace(routing, cost_incomplete=True),
    }
    metrics = AgentMetrics(1, 0.2, 300)
    session = SessionUsage.from_runs([("completed", usage, metrics)])
    assert session == SessionUsage(usage, 0, metrics)
    only_summary = UsageBreakdown.for_run(
        [InferenceUsageRecord("a", RUN_SUMMARY_PURPOSE, summary)], "completed"
    )
    assert only_summary is not None
    missing = SessionUsage.from_runs([("completed", only_summary, None)])
    assert missing and missing.recorded
    assert missing.missing_runs == 1
    assert missing.recorded.total.cost_usd == summary.cost_usd
    assert missing.recorded.total.cost_incomplete
    assert missing.recorded.total.usage_incomplete
    assert missing.recorded.by_purpose == {RUN_SUMMARY_PURPOSE: summary}

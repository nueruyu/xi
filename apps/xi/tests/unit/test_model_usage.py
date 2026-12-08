from dataclasses import replace
from decimal import Decimal

from xi.application.run import (
    EXECUTION_PURPOSE,
    RUN_SUMMARY_PURPOSE,
    InferenceUsage,
    ModelUsage,
    RunUsage,
    SessionUsage,
)


def test_session_usage_distinguishes_unknown_zero_and_partial_cost() -> None:
    usage = ModelUsage(2, 1, 40, 8, 12, 3, 4, Decimal("0.00000003"))
    execution = RunUsage({EXECUTION_PURPOSE: usage})
    assert SessionUsage.from_runs([("queued", None), ("cancelled", None)]) is None
    assert SessionUsage.from_runs([("completed", None)]) == SessionUsage(None, 1)
    result = SessionUsage.from_runs([("failed", execution), ("running", execution)])
    total = ModelUsage(4, 2, 80, 16, 24, 6, 8, Decimal("0.00000006"))
    assert result == SessionUsage(total, 0, {EXECUTION_PURPOSE: total})
    free = replace(usage, cost_usd=Decimal(0))
    assert SessionUsage.from_runs(
        [("completed", RunUsage({EXECUTION_PURPOSE: free}))]
    ) == SessionUsage(free, 0, {EXECUTION_PURPOSE: free})
    unpriced = replace(usage, cost_usd=None)
    missing = SessionUsage.from_runs([("completed", execution), ("interrupted", None)])
    partial = replace(usage, cost_incomplete=True, usage_incomplete=True)
    assert missing == SessionUsage(partial, 1, {EXECUTION_PURPOSE: partial})
    mixed = SessionUsage.from_runs(
        [("failed", RunUsage({EXECUTION_PURPOSE: unpriced})), ("stopped", execution)]
    )
    assert mixed and mixed.recorded
    assert mixed.recorded.cost_usd == usage.cost_usd
    assert mixed.recorded.cost_incomplete
    assert not mixed.recorded.usage_incomplete
    assert ModelUsage.total([unpriced]).cost_usd is None


def test_session_usage_keeps_peak_context_window_instead_of_summing() -> None:
    first = ModelUsage(
        1,
        0,
        40,
        8,
        0,
        0,
        0,
        Decimal(0),
        peak_context_window_used=0.25,
        history_tokens_estimate=300,
    )
    second = ModelUsage(
        1,
        0,
        60,
        12,
        0,
        0,
        0,
        Decimal(0),
        peak_context_window_used=0.6,
        history_tokens_estimate=250,
    )
    result = SessionUsage.from_runs(
        [
            ("completed", RunUsage({EXECUTION_PURPOSE: first})),
            ("completed", RunUsage({EXECUTION_PURPOSE: second})),
        ]
    )
    assert result and result.recorded
    assert result.recorded.peak_context_window_used == 0.6
    assert result.recorded.history_tokens_estimate == 250


def test_run_usage_aggregates_all_purposes_and_preserves_execution_context() -> None:
    execution = ModelUsage(
        2,
        1,
        40,
        10,
        0,
        0,
        0,
        Decimal("0.04"),
        peak_context_window_used=0.2,
        history_tokens_estimate=300,
    )
    summary = ModelUsage(
        3,
        0,
        20,
        5,
        0,
        0,
        0,
        Decimal("0.01"),
        peak_context_window_used=0.8,
    )
    routing = ModelUsage(1, 0, 4, 1, 0, 0, 0, None)
    usage = RunUsage.from_inferences(
        [
            InferenceUsage("r", EXECUTION_PURPOSE, execution),
            InferenceUsage("a", RUN_SUMMARY_PURPOSE, summary),
            InferenceUsage("b", RUN_SUMMARY_PURPOSE, summary),
            InferenceUsage("c", "routing", routing),
        ]
    )
    total = usage.total
    assert total is not None
    assert total.requests == 9
    assert total.input_tokens == 84
    assert total.output_tokens == 21
    assert total.cost_usd == Decimal("0.06")
    assert total.cost_incomplete
    assert not total.usage_incomplete
    assert total.peak_context_window_used == 0.2
    assert total.history_tokens_estimate == 300
    assert usage.by_purpose[RUN_SUMMARY_PURPOSE] == ModelUsage.total([summary, summary])
    session = SessionUsage.from_runs([("completed", usage)])
    assert session == SessionUsage(total, 0, usage.by_purpose)
    missing = SessionUsage.from_runs(
        [("completed", RunUsage({RUN_SUMMARY_PURPOSE: summary}))]
    )
    assert missing and missing.recorded
    assert missing.missing_runs == 1
    assert missing.recorded.cost_usd == summary.cost_usd
    assert missing.recorded.cost_incomplete and missing.recorded.usage_incomplete
    assert missing.usage_by_purpose == {RUN_SUMMARY_PURPOSE: summary}

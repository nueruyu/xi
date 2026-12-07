from dataclasses import replace
from decimal import Decimal

from xi.application.run import ModelUsage, RunUsage, SessionUsage


def test_session_usage_distinguishes_unknown_zero_and_partial_cost() -> None:
    usage = ModelUsage(2, 1, 40, 8, 12, 3, 4, Decimal("0.00000003"))
    assert SessionUsage.from_runs([("queued", None), ("cancelled", None)]) is None
    assert SessionUsage.from_runs([("completed", None)]) == SessionUsage(None, 1)
    result = SessionUsage.from_runs(
        [("failed", RunUsage(usage)), ("running", RunUsage(usage))]
    )
    assert result == SessionUsage(
        ModelUsage(4, 2, 80, 16, 24, 6, 8, Decimal("0.00000006")), 0
    )
    free = replace(usage, cost_usd=Decimal(0))
    assert SessionUsage.from_runs([("completed", RunUsage(free))]) == SessionUsage(
        free, 0
    )
    unpriced = replace(usage, cost_usd=None)
    assert SessionUsage.from_runs(
        [("completed", RunUsage(usage)), ("interrupted", None)]
    ) == SessionUsage(unpriced, 1)
    mixed = SessionUsage.from_runs(
        [("failed", RunUsage(unpriced)), ("stopped", RunUsage(usage))]
    )
    assert mixed and mixed.recorded and mixed.recorded.cost_usd is None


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
        [("completed", RunUsage(first)), ("completed", RunUsage(second))]
    )

    assert result and result.recorded
    assert result.recorded.peak_context_window_used == 0.6
    assert result.recorded.history_tokens_estimate == 250


def test_run_usage_keeps_execution_context_and_summary_cost_separate() -> None:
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
        2,
        20,
        5,
        0,
        0,
        0,
        Decimal("0.01"),
        peak_context_window_used=0.8,
    )
    usage = RunUsage(execution, summary)
    total = usage.total
    assert total is not None
    assert total.requests == 5
    assert total.input_tokens == 60
    assert total.output_tokens == 15
    assert total.cost_usd == Decimal("0.05")
    assert total.peak_context_window_used == 0.2
    assert total.history_tokens_estimate == 300
    session = SessionUsage.from_runs([("completed", usage)])
    assert session == SessionUsage(total, 0, summary)
    missing = SessionUsage.from_runs([("completed", RunUsage(None, summary))])
    assert missing and missing.recorded
    assert missing.missing_runs == 1
    assert missing.recorded.cost_usd is None
    assert missing.summary_usage == summary

from dataclasses import replace
from decimal import Decimal

from xi_core.application.run import ModelUsage, SessionUsage


def test_session_usage_distinguishes_unknown_zero_and_partial_cost() -> None:
    usage = ModelUsage(2, 1, 40, 8, 12, 3, 4, Decimal("0.00000003"))
    assert SessionUsage.from_runs([("queued", None), ("cancelled", None)]) is None
    assert SessionUsage.from_runs([("completed", None)]) == SessionUsage(None, 1)
    result = SessionUsage.from_runs([("failed", usage), ("running", usage)])
    assert result == SessionUsage(
        ModelUsage(4, 2, 80, 16, 24, 6, 8, Decimal("0.00000006")), 0
    )
    free = replace(usage, cost_usd=Decimal(0))
    assert SessionUsage.from_runs([("completed", free)]) == SessionUsage(free, 0)
    unpriced = replace(usage, cost_usd=None)
    assert SessionUsage.from_runs(
        [("completed", usage), ("interrupted", None)]
    ) == SessionUsage(unpriced, 1)
    mixed = SessionUsage.from_runs([("failed", unpriced), ("stopped", usage)])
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

    result = SessionUsage.from_runs([("completed", first), ("completed", second)])

    assert result and result.recorded
    assert result.recorded.peak_context_window_used == 0.6
    assert result.recorded.history_tokens_estimate == 250

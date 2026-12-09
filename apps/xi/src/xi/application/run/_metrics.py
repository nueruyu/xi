from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AgentMetrics:
    """Agent execution statistics, independent of model consumption."""

    tool_calls: int
    peak_context_window_used: float | None = None
    history_tokens_estimate: int | None = None

    @classmethod
    def total(cls, items: list["AgentMetrics"]) -> "AgentMetrics":
        history_estimates = [
            item.history_tokens_estimate
            for item in items
            if item.history_tokens_estimate is not None
        ]
        return cls(
            sum(item.tool_calls for item in items),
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

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AgentMetrics:
    tool_calls: int
    peak_context_window_used: float | None = None
    history_tokens_estimate: int | None = None

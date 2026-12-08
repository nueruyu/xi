from collections.abc import Awaitable, Callable

from agent import AgentMetrics as RuntimeMetrics
from agent import AgentObserver
from agent import ModelUsage as RuntimeUsage
from agent.events import AgentEvent

from ...application.run import AgentMetrics, ModelUsage
from ._exceptions import UsageRecordingError

ObserveUsage = Callable[[RuntimeUsage], Awaitable[None]]


def model_usage(usage: RuntimeUsage) -> ModelUsage:
    return ModelUsage(
        usage.requests,
        usage.input_tokens,
        usage.output_tokens,
        usage.cache_read_tokens,
        usage.cache_write_tokens,
        usage.reasoning_tokens,
        usage.cost_usd,
        usage.unmeasured_requests,
        usage.cost_incomplete,
        usage.usage_incomplete,
    )


def agent_metrics(metrics: RuntimeMetrics) -> AgentMetrics:
    return AgentMetrics(
        metrics.tool_calls,
        metrics.peak_context_window_used,
        metrics.history_tokens_estimate,
    )


class UsageObserver(AgentObserver):
    """Observe model usage without forwarding execution events."""

    def __init__(self, observe: ObserveUsage) -> None:
        self._observe = observe

    async def on_event(self, event: AgentEvent) -> None:
        if isinstance(event, RuntimeUsage):
            await self._observe(event)


__all__ = [
    "ObserveUsage",
    "UsageObserver",
    "UsageRecordingError",
    "agent_metrics",
    "model_usage",
]

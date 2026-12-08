from agent.events import AgentUsage

from ...application.run import ModelUsage


def model_usage(usage: AgentUsage) -> ModelUsage:
    return ModelUsage(
        usage.requests,
        usage.tool_calls,
        usage.input_tokens,
        usage.output_tokens,
        usage.cache_read_tokens,
        usage.cache_write_tokens,
        usage.reasoning_tokens,
        usage.cost_usd,
        usage.unmeasured_requests,
        usage.peak_context_window_used,
        usage.history_tokens_estimate,
        usage.cost_incomplete,
        usage.usage_incomplete,
    )

from collections.abc import Awaitable, Callable
from uuid import uuid4

from agent import Agent, AgentConfig, AgentRequest
from agent_context import Summary

from ..agent_usage import ObserveUsage, UsageObserver

SummaryInference = Callable[[str, str, ObserveUsage], Awaitable[Summary]]


def summary_inference(config: AgentConfig) -> SummaryInference:
    agent = Agent(config)

    async def generate(
        content: str, instructions: str, observe: ObserveUsage
    ) -> Summary:
        invocation_id = uuid4().hex
        return await agent.run(
            AgentRequest(invocation_id, invocation_id, content, instructions),
            output_type=Summary,
            observer=UsageObserver(observe),
            stream_events=False,
        )

    return generate

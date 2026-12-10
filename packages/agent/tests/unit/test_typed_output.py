from dataclasses import dataclass
from decimal import Decimal

import pytest
from agent import (
    Agent,
    AgentConfig,
    AgentMetrics,
    AgentObserver,
    AgentRequest,
    ModelUsage,
)
from agent.events import AgentEvent
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage


@dataclass
class Result:
    title: str


class Observer(AgentObserver):
    def __init__(self) -> None:
        self.events: list[AgentEvent] = []

    async def on_event(self, event: AgentEvent) -> None:
        self.events.append(event)


@pytest.mark.parametrize("fail", [False, True])
async def test_typed_agent_output_records_paid_responses_on_success_and_failure(
    fail: bool,
) -> None:
    requests = 0
    observer = Observer()

    async def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal requests
        requests += 1
        assert not info.function_tools
        if fail and requests > 1:
            raise RuntimeError("Provider failed after a measured response")
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name,
                    {} if fail else {"title": "Done"},
                )
            ],
            usage=RequestUsage(input_tokens=20, output_tokens=5, cost=Decimal("0.02")),
        )

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = FunctionModel(respond)
    request = AgentRequest("run", "conversation", "Summarize", "Keep it brief")
    if fail:
        with pytest.raises(RuntimeError, match="Provider failed"):
            await agent.run(
                request, output_type=Result, observer=observer, stream_events=False
            )
    else:
        result = await agent.run(
            request, output_type=Result, observer=observer, stream_events=False
        )
        assert result.output == Result("Done")
        assert result.output_ids == ()
    observations = [e for e in observer.events if isinstance(e, ModelUsage)]
    assert observations[0].usage_incomplete
    final = observations[-1]
    assert final.input_tokens >= 20
    assert final.output_tokens >= 5
    assert final.cost_usd == Decimal("0.02")
    metrics = [e for e in observer.events if isinstance(e, AgentMetrics)]
    assert metrics
    assert metrics[-1].tool_calls == 0
    if fail:
        assert requests == 2
        assert final.cost_incomplete and final.usage_incomplete
    else:
        assert requests == 1
        assert not final.cost_incomplete and not final.usage_incomplete

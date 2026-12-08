from dataclasses import dataclass
from decimal import Decimal

import pytest
from agent import AgentConfig, StructuredInference
from agent.events import AgentUsage
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage


@dataclass
class Result:
    title: str


@pytest.mark.parametrize("fail", [False, True])
async def test_structured_inference_records_paid_responses_on_success_and_failure(
    fail: bool,
) -> None:
    requests = 0
    observations: list[AgentUsage] = []

    async def observe(usage: AgentUsage) -> None:
        observations.append(usage)

    async def respond(
        messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        nonlocal requests
        requests += 1
        if fail and requests > 1:
            raise RuntimeError("Provider failed after a measured response")
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name,
                    {} if fail else {"title": "Done"},
                )
            ],
            usage=RequestUsage(
                input_tokens=20, output_tokens=5, cost=Decimal("0.02")
            ),
        )

    inference = StructuredInference(AgentConfig("openai:test"))
    inference._model = FunctionModel(respond)
    if fail:
        with pytest.raises(RuntimeError, match="Provider failed"):
            await inference.infer(
                Result, "Summarize", instructions="Keep it brief", observe=observe
            )
    else:
        result = await inference.infer(
            Result, "Summarize", instructions="Keep it brief", observe=observe
        )
        assert result == Result("Done")
    assert observations[0].usage_incomplete
    final = observations[-1]
    assert final.input_tokens >= 20
    assert final.output_tokens >= 5
    assert final.cost_usd == Decimal("0.02")
    assert final.history_tokens_estimate is None
    if fail:
        assert requests == 2
        assert final.cost_incomplete and final.usage_incomplete
    else:
        assert requests == 1
        assert not final.cost_incomplete and not final.usage_incomplete

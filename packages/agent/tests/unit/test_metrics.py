from unittest.mock import Mock

import pytest
from agent import AgentMetrics
from agent._pydantic._metrics import PydanticAgentMetricsMeter
from pydantic_ai import RunContext, RunUsage
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RequestUsage


@pytest.mark.parametrize("interrupted", [False, True])
async def test_context_window_uses_current_sdk_response_on_completion_or_interruption(
    interrupted: bool,
) -> None:
    observations: list[AgentMetrics] = []

    async def observe(metrics: AgentMetrics) -> None:
        observations.append(metrics)

    meter = PydanticAgentMetricsMeter(observe)
    previous = ModelResponse(
        parts=[], usage=RequestUsage(input_tokens=90), run_id="previous"
    )
    ctx = RunContext(
        deps=None,
        model=TestModel(profile={"context_window": 100}),
        usage=RunUsage(requests=1),
        messages=[previous],
        run_id="current",
    )
    await meter._before_model_request(ctx, Mock(spec=ModelRequestContext))
    await meter.publish()
    assert observations[-1].peak_context_window_used is None

    response = ModelResponse(
        parts=[TextPart("partial" if interrupted else "done")],
        usage=RequestUsage(input_tokens=125, output_tokens=10),
        metadata={"__pydantic_ai__": {"context_input_tokens": 60}},
        run_id="current",
    )
    ctx.messages.append(response)
    ctx.usage.input_tokens = 125
    ctx.usage.output_tokens = 10
    if interrupted:
        await meter.publish()
    else:
        await meter._step(ctx, node=Mock(), result=Mock())
    assert observations[-1].peak_context_window_used == pytest.approx(0.7)
    assert all(item.history_tokens_estimate is None for item in observations)
    await meter.finish()
    assert observations[-1].history_tokens_estimate is not None
    assert observations[-1].history_tokens_estimate > 0

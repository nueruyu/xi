import weakref
from decimal import Decimal
from unittest.mock import Mock

import pytest
from agent._pydantic._usage import PydanticUsageMeter
from agent.events import AgentUsage
from pydantic_ai import RunContext
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RequestUsage


async def test_meter_retains_totals_after_the_sdk_prices_each_response() -> None:
    summaries: list[AgentUsage] = []

    async def observe(usage: AgentUsage) -> None:
        assert isinstance(usage, AgentUsage)
        summaries.append(usage)

    meter = PydanticUsageMeter(observe)
    for price in (Decimal("0.02"), Decimal(0), None):
        response = ModelResponse(parts=[TextPart("model output")])
        ref = weakref.ref(response)
        await meter._response(
            Mock(spec=RunContext),
            request_context=Mock(spec=ModelRequestContext),
            response=response,
        )
        # The SDK may finish pricing after the response hook and before the node completes.
        response.usage.cost = price
        meter.usage.requests += 1
        if price is not None:
            meter.usage.cost = (meter.usage.cost or Decimal(0)) + price
        await meter.publish()
        await meter.publish()
        del response
        assert ref() is None
    assert [item.cost_usd for item in summaries] == [
        Decimal("0.02"),
        Decimal("0.02"),
        Decimal("0.02"),
    ]
    assert [item.cost_incomplete for item in summaries] == [False, False, True]


@pytest.mark.parametrize("interrupted", [False, True])
async def test_context_window_uses_current_sdk_response_on_completion_or_interruption(
    interrupted: bool,
) -> None:
    summaries: list[AgentUsage] = []

    async def observe(summary: AgentUsage) -> None:
        summaries.append(summary)

    meter = PydanticUsageMeter(observe)
    previous = ModelResponse(
        parts=[], usage=RequestUsage(input_tokens=90), run_id="previous"
    )
    ctx = RunContext(
        deps=None,
        model=TestModel(profile={"context_window": 100}),
        usage=meter.usage,
        messages=[previous],
        run_id="current",
    )
    await meter._before_model_request(ctx, Mock(spec=ModelRequestContext))
    meter.usage.requests = 1
    await meter.publish()
    assert summaries[-1].peak_context_window_used is None

    response = ModelResponse(
        parts=[TextPart("partial" if interrupted else "done")],
        usage=RequestUsage(input_tokens=125, output_tokens=10),
        # The SDK records the actual context input separately for multi-request decodes.
        metadata={"__pydantic_ai__": {"context_input_tokens": 60}},
        run_id="current",
    )
    if not interrupted:
        await meter._response(
            ctx, request_context=Mock(spec=ModelRequestContext), response=response
        )
    ctx.messages.append(response)
    meter.usage.input_tokens = 125
    meter.usage.output_tokens = 10
    if interrupted:
        await meter.publish()
    else:
        await meter._step(ctx, node=Mock(), result=Mock())
    assert summaries[-1].peak_context_window_used == pytest.approx(0.7)
    assert all(item.history_tokens_estimate is None for item in summaries)
    await meter.finish()
    assert summaries[-1].history_tokens_estimate is not None
    assert summaries[-1].history_tokens_estimate > 0

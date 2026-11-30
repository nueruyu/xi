import weakref
from decimal import Decimal
from unittest.mock import Mock

import pytest
from pydantic_ai import RunContext
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RequestUsage
from xi_core.application.run import ExecutionObservation, ModelUsage
from xi_core.infrastructure.pydantic_agent._usage import RunMeter


async def test_meter_retains_totals_after_the_sdk_prices_each_response() -> None:
    summaries: list[ModelUsage] = []

    async def observe(usage: ExecutionObservation) -> None:
        assert isinstance(usage, ModelUsage)
        summaries.append(usage)

    meter = RunMeter(observe)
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
        await meter.persist()
        await meter.persist()
        del response
        assert ref() is None
    assert [item.cost_usd for item in summaries] == [
        Decimal("0.02"),
        Decimal("0.02"),
        None,
    ]


@pytest.mark.parametrize("interrupted", [False, True])
async def test_context_window_uses_current_sdk_response_on_completion_or_interruption(
    interrupted: bool,
) -> None:
    summaries: list[ModelUsage] = []

    async def observe(summary: ModelUsage) -> None:
        summaries.append(summary)

    meter = RunMeter(observe)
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
    await meter.persist()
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
        await meter.persist()
    else:
        await meter._step(ctx, node=Mock(), result=Mock())
    assert summaries[-1].peak_context_window_used == pytest.approx(0.7)

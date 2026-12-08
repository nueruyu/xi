import weakref
from decimal import Decimal
from unittest.mock import Mock

from agent import ModelUsage
from agent._pydantic._usage import PydanticUsageMeter
from pydantic_ai import RunContext
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models import ModelRequestContext


async def test_meter_retains_totals_after_the_sdk_prices_each_response() -> None:
    summaries: list[ModelUsage] = []

    async def observe(usage: ModelUsage) -> None:
        assert isinstance(usage, ModelUsage)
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

from collections.abc import Awaitable, Callable
from decimal import Decimal

from pydantic_ai import RunContext, RunUsage
from pydantic_ai.capabilities import Hooks
from pydantic_ai.capabilities.abstract import AgentNode, NodeResult
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import ModelRequestContext

from .._usage import ModelUsage


def _valid_price(price: Decimal | None) -> Decimal | None:
    return price if price is not None and price.is_finite() and price >= 0 else None


def _price(response: ModelResponse) -> Decimal | None:
    price = response.usage.cost
    if response.provider_name == "openrouter":
        reported = (response.provider_details or {}).get("cost")
        if isinstance(reported, (int, float, Decimal)) and not isinstance(
            reported, bool
        ):
            price = Decimal(str(reported))
    return _valid_price(price)


class PydanticUsageMeter:
    def __init__(self, observe: Callable[[ModelUsage], Awaitable[None]]) -> None:
        self.usage = RunUsage()
        self._observe = observe
        self._pending_prices: list[ModelResponse] = []
        self._response_count = 0
        self._price_adjustment = Decimal(0)
        self._has_reported_price = False
        self._cost_incomplete = False
        self._usage_incomplete = False
        self._awaiting_response = False
        self._last: ModelUsage | None = None

    async def start(self) -> None:
        # A process interruption before the first response leaves an unknown amount.
        initial = ModelUsage(
            0, 0, 0, 0, 0, 0, None, cost_incomplete=True, usage_incomplete=True
        )
        await self._observe(initial)
        self._last = initial

    def hooks(self) -> Hooks:
        return Hooks(
            before_model_request=self._before_model_request,
            after_model_request=self._response,
            after_node_run=self._step,
        )

    async def _before_model_request(
        self, ctx: RunContext, request_context: ModelRequestContext
    ) -> ModelRequestContext:
        self._awaiting_response = True
        return request_context

    async def _response(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        self._pending_prices.append(response)
        self._awaiting_response = False
        return response

    async def _step(
        self, ctx: RunContext, *, node: AgentNode, result: NodeResult
    ) -> NodeResult:
        await self.publish()
        return result

    async def publish(self) -> None:
        usage = self.usage
        if (
            not usage.requests
            and not usage.has_values()
            and not usage.unmeasured_requests
            and not self._awaiting_response
        ):
            return
        # The SDK finalizes response prices by the end of the graph node.
        for response in self._pending_prices:
            price = _price(response)
            self._response_count += 1
            sdk_price = _valid_price(response.usage.cost)
            if price is None:
                self._cost_incomplete = True
            else:
                # The SDK already aggregates billed retries and response costs.
                # Adjust only for an independently reported provider price.
                self._has_reported_price = True
                self._price_adjustment += price - (sdk_price or Decimal(0))
            for attempt in response.failed_attempts or ():
                if attempt.usage is None or attempt.usage.unmeasured_requests:
                    self._usage_incomplete = True
                if attempt.usage is None or _valid_price(attempt.usage.cost) is None:
                    self._cost_incomplete = True
        self._pending_prices.clear()
        sdk_total = _valid_price(usage.cost)
        cost = (
            (sdk_total or Decimal(0)) + self._price_adjustment
            if sdk_total is not None or self._has_reported_price
            else None
        )
        incomplete_usage = (
            self._usage_incomplete
            or self._awaiting_response
            or usage.unmeasured_requests > 0
            or self._response_count != usage.requests
        )
        summary = ModelUsage(
            usage.requests,
            usage.input_tokens,
            usage.output_tokens,
            usage.cache_read_tokens,
            usage.cache_write_tokens,
            usage.output_reasoning_tokens,
            cost,
            usage.unmeasured_requests,
            cost_incomplete=self._cost_incomplete or incomplete_usage or cost is None,
            usage_incomplete=incomplete_usage,
        )
        if summary != self._last:
            await self._observe(summary)
            self._last = summary

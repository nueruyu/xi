from collections.abc import Awaitable, Callable
from decimal import Decimal

from pydantic_ai import RunContext, RunUsage
from pydantic_ai.capabilities import Hooks
from pydantic_ai.capabilities.abstract import AgentNode, NodeResult
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import ModelRequestContext

from ...application.run import ModelUsage


def _price(response: ModelResponse) -> Decimal | None:
    # The SDK fills usage.cost with the provider price or a catalog estimate.
    # Failed attempts can carry additional billed usage outside the final response.
    if response.failed_attempts:
        return None
    price = response.usage.cost
    if response.provider_name == "openrouter":
        reported = (response.provider_details or {}).get("cost")
        if isinstance(reported, (int, float, Decimal)) and not isinstance(
            reported, bool
        ):
            price = Decimal(str(reported))
    return price if price is not None and price.is_finite() and price >= 0 else None


class RunMeter:
    def __init__(self, observe: Callable[[ModelUsage], Awaitable[None]]) -> None:
        self.usage = RunUsage()
        self._observe = observe
        self._pending_prices: list[ModelResponse] = []
        self._response_count = 0
        self._cost: Decimal | None = Decimal(0)
        self._last: ModelUsage | None = None

    def hooks(self) -> Hooks:
        return Hooks(after_model_request=self._response, after_node_run=self._step)

    async def _response(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        self._pending_prices.append(response)
        return response

    async def _step(
        self, ctx: RunContext, *, node: AgentNode, result: NodeResult
    ) -> NodeResult:
        await self.persist()
        return result

    async def persist(self) -> None:
        usage = self.usage
        if not usage.requests and not usage.has_values():
            return
        # The SDK finalizes response prices by the end of the graph node.
        for response in self._pending_prices:
            price = _price(response)
            self._response_count += 1
            if self._cost is not None:
                self._cost = None if price is None else self._cost + price
        self._pending_prices.clear()
        summary = ModelUsage(
            usage.requests,
            usage.tool_calls,
            usage.input_tokens,
            usage.output_tokens,
            usage.cache_read_tokens,
            usage.cache_write_tokens,
            usage.output_reasoning_tokens,
            self._cost
            if usage.requests and self._response_count == usage.requests
            else None,
            usage.unmeasured_requests,
        )
        if summary != self._last:
            await self._observe(summary)
            self._last = summary

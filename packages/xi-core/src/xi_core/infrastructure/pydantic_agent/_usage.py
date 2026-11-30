from decimal import Decimal

from pydantic_ai import RunContext, RunUsage
from pydantic_ai.capabilities import Hooks
from pydantic_ai.capabilities.abstract import AgentNode, NodeResult
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import ModelRequestContext

from ...application.run import ModelUsage, Observe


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
    def __init__(self, observe: Observe) -> None:
        self.usage = RunUsage()
        self._observe = observe
        self._responses: list[ModelResponse] = []
        self._last: ModelUsage | None = None
        self._peak_context_window_used: float | None = None

    def hooks(self) -> Hooks:
        return Hooks(after_model_request=self._response, after_node_run=self._step)

    async def _response(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        self._responses.append(response)
        return response

    async def _step(
        self, ctx: RunContext, *, node: AgentNode, result: NodeResult
    ) -> NodeResult:
        context_window_used = ctx.context_window_used
        if context_window_used is not None and (
            self._peak_context_window_used is None
            or context_window_used > self._peak_context_window_used
        ):
            self._peak_context_window_used = context_window_used
        await self.persist()
        return result

    async def persist(self) -> None:
        usage = self.usage
        if not usage.requests and not usage.has_values():
            return
        prices = [_price(response) for response in self._responses]
        known = [price for price in prices if price is not None]
        summary = ModelUsage(
            usage.requests,
            usage.tool_calls,
            usage.input_tokens,
            usage.output_tokens,
            usage.cache_read_tokens,
            usage.cache_write_tokens,
            usage.output_reasoning_tokens,
            sum(known, Decimal(0))
            if usage.requests and len(known) == len(prices) == usage.requests
            else None,
            usage.unmeasured_requests,
            self._peak_context_window_used,
        )
        if summary != self._last:
            await self._observe(summary)
            self._last = summary

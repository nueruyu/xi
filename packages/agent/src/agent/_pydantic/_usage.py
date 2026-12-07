from collections.abc import Awaitable, Callable
from decimal import Decimal

from pydantic_ai import RunContext, RunUsage
from pydantic_ai.capabilities import Hooks
from pydantic_ai.capabilities.abstract import AgentNode, NodeResult
from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter, ModelResponse
from pydantic_ai.models import ModelRequestContext

from ..events import AgentUsage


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


class PydanticUsageMeter:
    def __init__(self, observe: Callable[[AgentUsage], Awaitable[None]]) -> None:
        self.usage = RunUsage()
        self._observe = observe
        self._pending_prices: list[ModelResponse] = []
        self._response_count = 0
        self._cost: Decimal | None = Decimal(0)
        self._last: AgentUsage | None = None
        self._peak_context_window_used: float | None = None
        self._history_tokens_estimate: int | None = None
        self._request_context: RunContext | None = None
        self._latest_context: RunContext | None = None

    def hooks(self) -> Hooks:
        return Hooks(
            before_model_request=self._before_model_request,
            after_model_request=self._response,
            after_node_run=self._step,
        )

    async def _before_model_request(
        self, ctx: RunContext, request_context: ModelRequestContext
    ) -> ModelRequestContext:
        # Its live history also receives the SDK's partial response on cancellation.
        self._request_context = ctx
        self._latest_context = ctx
        return request_context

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
        self._latest_context = ctx
        await self.publish()
        return result

    def _measure_history(self, messages: list[ModelMessage]) -> None:
        size = len(ModelMessagesTypeAdapter.dump_json(messages)) if messages else 0
        self._history_tokens_estimate = (size + 2) // 3

    async def finish(self, *, measure_history: bool = True) -> None:
        if measure_history and self._latest_context is not None:
            self._measure_history(self._latest_context.messages)
        await self.publish()

    async def publish(self) -> None:
        usage = self.usage
        if not usage.requests and not usage.has_values():
            return
        self._update_context_window()
        # The SDK finalizes response prices by the end of the graph node.
        for response in self._pending_prices:
            price = _price(response)
            self._response_count += 1
            if self._cost is not None:
                self._cost = None if price is None else self._cost + price
        self._pending_prices.clear()
        summary = AgentUsage(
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
            self._peak_context_window_used,
            self._history_tokens_estimate,
        )
        if summary != self._last:
            await self._observe(summary)
            self._last = summary

    def _update_context_window(self) -> None:
        ctx = self._request_context
        if ctx is None or not ctx.messages:
            return
        response = ctx.messages[-1]
        if (
            not isinstance(response, ModelResponse)
            or ctx.run_id is None
            or response.run_id != ctx.run_id
        ):
            return
        self._request_context = None
        context_window_used = ctx.context_window_used
        if context_window_used is not None and (
            self._peak_context_window_used is None
            or context_window_used > self._peak_context_window_used
        ):
            self._peak_context_window_used = context_window_used

from decimal import Decimal

from pydantic_ai import RunContext, RunUsage
from pydantic_ai.capabilities import Hooks
from pydantic_ai.capabilities.abstract import AgentNode, NodeResult
from pydantic_ai.messages import ModelMessage, ModelResponse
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


def _estimate_history_tokens(messages: list[ModelMessage]) -> int:
    """Roughly estimate tokens from the UTF-8 size of saved model messages."""
    if not messages:
        return 0
    return (len(repr(messages).encode("utf-8")) + 2) // 3


class RunMeter:
    def __init__(self, observe: Observe) -> None:
        self.usage = RunUsage()
        self._observe = observe
        self._responses: list[ModelResponse] = []
        self._last: ModelUsage | None = None
        self._peak_context_window_used: float | None = None
        self._history_tokens_estimate: int | None = None
        self._request_usage_start: tuple[int, int] | None = None
        self._request_context_window: int | None = None

    def hooks(self) -> Hooks:
        return Hooks(
            before_model_request=self._before_model_request,
            after_model_request=self._response,
            after_node_run=self._step,
        )

    async def _before_model_request(
        self, ctx: RunContext, request_context: ModelRequestContext
    ) -> ModelRequestContext:
        self._request_usage_start = (self.usage.input_tokens, self.usage.output_tokens)
        self._request_context_window = ctx.model.context_window
        return request_context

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
        self._history_tokens_estimate = _estimate_history_tokens(ctx.messages)
        latest_response = next(
            (
                message
                for message in reversed(ctx.messages)
                if isinstance(message, ModelResponse)
            ),
            None,
        )
        if (
            ctx.run_id is not None
            and latest_response is not None
            and latest_response.run_id == ctx.run_id
        ):
            self._record_context_window_used(ctx.context_window_used)
            self._request_usage_start = None
            self._request_context_window = None
        await self.persist()
        return result

    async def persist(self) -> None:
        usage = self.usage
        if not usage.requests and not usage.has_values():
            return
        self._record_pending_request_context()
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
            self._history_tokens_estimate,
        )
        if summary != self._last:
            await self._observe(summary)
            self._last = summary

    def _record_pending_request_context(self) -> None:
        if self._request_usage_start is None:
            return
        if (
            self._request_context_window is not None
            and self._request_context_window > 0
        ):
            input_start, output_start = self._request_usage_start
            input_tokens = self.usage.input_tokens - input_start
            output_tokens = self.usage.output_tokens - output_start
            if (
                input_tokens >= 0
                and output_tokens >= 0
                and input_tokens + output_tokens > 0
            ):
                self._record_context_window_used(
                    (input_tokens + output_tokens) / self._request_context_window
                )
        self._request_usage_start = None
        self._request_context_window = None

    def _record_context_window_used(self, context_window_used: float | None) -> None:
        if context_window_used is not None and (
            self._peak_context_window_used is None
            or context_window_used > self._peak_context_window_used
        ):
            self._peak_context_window_used = context_window_used

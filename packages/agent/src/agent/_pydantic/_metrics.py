from collections.abc import Awaitable, Callable

from pydantic_ai import RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.capabilities.abstract import AgentNode, NodeResult
from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelResponse
from pydantic_ai.models import ModelRequestContext

from .._metrics import AgentMetrics


class PydanticAgentMetricsMeter:
    """Measure execution statistics without affecting inference accounting."""

    def __init__(self, observe: Callable[[AgentMetrics], Awaitable[None]]) -> None:
        self._observe = observe
        self._request_context: RunContext | None = None
        self._latest_context: RunContext | None = None
        self._peak_context_window_used: float | None = None
        self._history_tokens_estimate: int | None = None
        self._last: AgentMetrics | None = None

    def hooks(self) -> Hooks:
        return Hooks(
            before_model_request=self._before_model_request,
            after_node_run=self._step,
        )

    async def _before_model_request(
        self, ctx: RunContext, request_context: ModelRequestContext
    ) -> ModelRequestContext:
        self._request_context = ctx
        self._latest_context = ctx
        return request_context

    async def _step(
        self, ctx: RunContext, *, node: AgentNode, result: NodeResult
    ) -> NodeResult:
        self._latest_context = ctx
        await self.publish()
        return result

    async def finish(self) -> None:
        ctx = self._latest_context
        if ctx is not None:
            size = (
                len(ModelMessagesTypeAdapter.dump_json(ctx.messages))
                if ctx.messages
                else 0
            )
            self._history_tokens_estimate = (size + 2) // 3
        await self.publish()

    async def publish(self) -> None:
        ctx = self._latest_context
        if ctx is None or not ctx.usage.requests:
            return
        self._update_context_window()
        metrics = AgentMetrics(
            ctx.usage.tool_calls,
            self._peak_context_window_used,
            self._history_tokens_estimate,
        )
        if metrics != self._last:
            await self._observe(metrics)
            self._last = metrics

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
        used = ctx.context_window_used
        if used is not None and (
            self._peak_context_window_used is None
            or used > self._peak_context_window_used
        ):
            self._peak_context_window_used = used

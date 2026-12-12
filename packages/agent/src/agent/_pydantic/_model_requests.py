from typing import Literal

from pydantic_ai import RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import ModelRequestContext

from .._cancellation import complete_before_cancellation
from .._observer import AgentObserver
from ..events import ModelRequestActivity


class PydanticModelRequestTracker:
    def __init__(self, observer: AgentObserver) -> None:
        self._observer = observer
        self._request_active = False

    def hooks(self) -> Hooks:
        return Hooks(
            before_model_request=self._before_model_request,
            after_model_request=self._after_model_request,
        )

    async def _before_model_request(
        self, ctx: RunContext, request_context: ModelRequestContext
    ) -> ModelRequestContext:
        await complete_before_cancellation(self._start_request())
        return request_context

    async def _start_request(self) -> None:
        # A retry can advance the graph without a response hook for the previous step.
        await self.finish_request("failed")
        await self._observer.on_event(ModelRequestActivity("started"))
        self._request_active = True

    async def _after_model_request(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        await complete_before_cancellation(self.finish_request("completed"))
        return response

    async def finish_request(
        self, state: Literal["completed", "failed", "cancelled"]
    ) -> None:
        if self._request_active:
            self._request_active = False
            await self._observer.on_event(ModelRequestActivity(state))

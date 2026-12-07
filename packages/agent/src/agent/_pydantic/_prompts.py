from pydantic_ai import RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import ModelRequestContext

from .._observer import AgentObserver
from .._prompt import UserPromptReceiver
from ..events import UserPromptDelivered


class PromptDeliveryTracker:
    def __init__(self, receiver: UserPromptReceiver, observer: AgentObserver) -> None:
        self._receiver = receiver
        self._observer = observer
        self._enqueued: dict[str, str] = {}
        self._delivered: set[str] = set()

    async def _enqueue(self, ctx: RunContext) -> None:
        for prompt in await self._receiver.receive():
            if prompt.id in self._delivered or prompt.id in self._enqueued.values():
                continue
            enqueue_id = ctx.enqueue(prompt.content)
            if enqueue_id is not None:
                self._enqueued[enqueue_id] = prompt.id

    def hooks(self) -> Hooks:
        return Hooks(
            before_model_request=self._before_request,
            after_model_request=self._after_request,
        )

    async def _before_request(
        self, ctx: RunContext, request: ModelRequestContext
    ) -> ModelRequestContext:
        await self._enqueue(ctx)
        return request

    async def _after_request(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        await self._enqueue(ctx)
        return response

    async def delivered(self, enqueue_id: str) -> None:
        prompt_id = self._enqueued.get(enqueue_id)
        if prompt_id is not None:
            await self._observer.on_event(UserPromptDelivered(prompt_id))
            self._delivered.add(prompt_id)
            self._enqueued.pop(enqueue_id, None)

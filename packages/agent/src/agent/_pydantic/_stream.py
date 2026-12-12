import json
from collections.abc import AsyncIterable
from typing import Literal, cast

from pydantic_ai import RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import (
    AgentStreamEvent,
    EnqueuedMessagesEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelResponse,
    ModelResponseOrigin,
    PartDeltaEvent,
    PartEndEvent,
    PartStartEvent,
    TextPart,
    ThinkingPart,
    ToolCallPart,
)
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.result import AgentStream

from .._cancellation import complete_before_cancellation
from .._observer import AgentObserver, GenerationPreview
from ..events import (
    ModelRequestActivity,
    ReasoningGenerated,
    TextGenerated,
    ToolCallRejected,
)
from ._preview import GenerationPreviewPublisher
from ._prompts import PromptDeliveryTracker


def _event_output_id(
    origin: ModelResponseOrigin | None, first_index: int | None
) -> str | None:
    if origin is None or first_index is None:
        return None
    return f"{origin.response_id}:{first_index}"


class PydanticStreamHandler:
    def __init__(
        self,
        observer: AgentObserver,
        prompts: PromptDeliveryTracker | None,
        accepted: set[str],
        internal_names: frozenset[str] = frozenset(),
    ) -> None:
        self._observer = observer
        self._prompts = prompts
        self._accepted = accepted
        self._internal_names = internal_names
        self._proposed: dict[str, ToolCallPart] = {}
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

    async def observe(
        self, _context: RunContext, events: AsyncIterable[AgentStreamEvent]
    ) -> None:
        preview = self._preview_for(events)
        try:
            await self._consume(events, preview)
        finally:
            if preview is not None:
                preview.clear()

    def _preview_for(
        self, events: AsyncIterable[AgentStreamEvent]
    ) -> GenerationPreviewPublisher | None:
        if isinstance(events, AgentStream):
            return GenerationPreviewPublisher(
                cast(AgentStream[object, object], events), self._publish_preview
            )
        return None

    def _publish_preview(self, preview: GenerationPreview | None) -> None:
        if preview is not None and preview.tool_name in self._internal_names:
            self._observer.on_preview(None)
        else:
            self._observer.on_preview(preview)

    async def _consume(
        self,
        events: AsyncIterable[AgentStreamEvent],
        preview: GenerationPreviewPublisher | None,
    ) -> None:
        first_index: int | None = None
        text_parts: list[str] = []
        async for event in events:
            if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                if first_index is None:
                    first_index = event.index
            if preview is not None:
                if isinstance(event, (PartStartEvent, PartDeltaEvent)):
                    preview.update(
                        event.index,
                        _event_output_id(event.origin, first_index),
                        first_index,
                    )
            if isinstance(event, EnqueuedMessagesEvent):
                if self._prompts is not None:
                    await self._prompts.delivered(event.enqueue_id)
            elif isinstance(event, FunctionToolCallEvent):
                part = event.part
                if part.tool_name not in self._internal_names:
                    self._proposed[part.tool_call_id] = part
            elif isinstance(event, FunctionToolResultEvent):
                result = event.part
                call = self._proposed.pop(result.tool_call_id, None)
                if result.tool_call_id in self._accepted:
                    self._accepted.remove(result.tool_call_id)
                elif call is not None and result.outcome != "success":
                    reason = result.content
                    await self._observer.on_event(
                        ToolCallRejected(
                            call.tool_call_id,
                            call.tool_name,
                            call.args,
                            reason
                            if isinstance(reason, str)
                            else json.dumps(reason, ensure_ascii=False, default=str),
                        )
                    )
            elif isinstance(event, PartEndEvent):
                part = event.part
                if isinstance(part, ThinkingPart) and part.content.strip():
                    await self._observer.on_event(ReasoningGenerated(part.content))
                elif isinstance(part, TextPart):
                    text_parts.append(part.content)
                    if event.next_part_kind == "text":
                        continue
                    text = "".join(text_parts)
                    if text.strip():
                        identifier = _event_output_id(event.origin, first_index)
                        await self._observer.on_event(TextGenerated(text, identifier))
                    first_index = None
                    text_parts.clear()
                if preview is not None:
                    preview.finish(event.index)

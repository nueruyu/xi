import json
from collections.abc import AsyncIterable
from itertools import groupby
from typing import cast

from pydantic_ai import RunContext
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

from .._observer import AgentObserver
from ..events import ReasoningGenerated, TextGenerated, ToolCallRejected
from ._preview import GenerationPreviewPublisher
from ._prompts import PromptDeliveryTracker

_RESPONSE_ID = "agent_stream_response_id"


def _output_id(response_id: str, first_index: int) -> str:
    return f"{response_id}:{first_index}"


def _event_output_id(
    origin: ModelResponseOrigin | None, first_index: int | None
) -> str | None:
    if origin is None or first_index is None:
        return None
    return _output_id(origin.response_id, first_index)


def _text_outputs(response: ModelResponse) -> list[tuple[int, str]]:
    outputs: list[tuple[int, str]] = []
    for is_text, parts in groupby(
        enumerate(response.parts), key=lambda item: isinstance(item[1], TextPart)
    ):
        if not is_text:
            continue
        group = list(parts)
        outputs.append(
            (
                group[0][0],
                "".join(
                    part.content for _, part in group if isinstance(part, TextPart)
                ),
            )
        )
    return outputs


class PydanticStreamHandler:
    def __init__(
        self,
        observer: AgentObserver,
        prompts: PromptDeliveryTracker | None,
        accepted: set[str],
    ) -> None:
        self._observer = observer
        self._prompts = prompts
        self._accepted = accepted
        self._proposed: dict[str, ToolCallPart] = {}

    async def observe(
        self, _context: RunContext, events: AsyncIterable[AgentStreamEvent]
    ) -> None:
        preview = self._preview_for(events)
        try:
            await self._consume(events, preview)
        finally:
            if preview is not None:
                preview.clear()

    def identify_response(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        # Associate the SDK's accepted response with its stream origin. Metadata
        # is local to the SDK history and is never sent to the model.
        if ctx.run_id is not None:
            origin = ModelResponseOrigin(
                run_id=ctx.run_id,
                run_step=ctx.run_step,
                attempt=request_context.attempt,
            )
            response.metadata = {
                **(response.metadata or {}),
                _RESPONSE_ID: origin.response_id,
            }
        return response

    def final_output_ids(self, response: ModelResponse) -> tuple[str, ...]:
        identifier = (response.metadata or {}).get(_RESPONSE_ID)
        if not isinstance(identifier, str):
            return ()
        return tuple(
            _output_id(identifier, start)
            for start, text in _text_outputs(response)
            if text.strip()
        )

    def _preview_for(
        self, events: AsyncIterable[AgentStreamEvent]
    ) -> GenerationPreviewPublisher | None:
        if isinstance(events, AgentStream):
            return GenerationPreviewPublisher(
                cast(AgentStream[object, object], events), self._observer.on_preview
            )
        return None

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
                elif isinstance(event, PartEndEvent) and not isinstance(
                    event.part, TextPart
                ):
                    preview.finish(event.index)
            if isinstance(event, EnqueuedMessagesEvent):
                if self._prompts is not None:
                    await self._prompts.delivered(event.enqueue_id)
            elif isinstance(event, FunctionToolCallEvent):
                part = event.part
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

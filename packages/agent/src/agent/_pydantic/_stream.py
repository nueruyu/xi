import json
from collections.abc import AsyncIterable
from typing import cast
from uuid import uuid4

from pydantic_ai import RunContext
from pydantic_ai.messages import (
    AgentStreamEvent,
    EnqueuedMessagesEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelResponse,
    PartDeltaEvent,
    PartEndEvent,
    PartStartEvent,
    TextPart,
    ThinkingPart,
    ToolCallPart,
)
from pydantic_ai.result import AgentStream

from .._observer import AgentObserver
from ..events import ReasoningGenerated, TextGenerated, ToolCallRejected
from ._preview import GenerationPreviewPublisher
from ._prompts import PromptDeliveryTracker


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
        self._output_ids: dict[int, str] = {}
        self._committed_ids: dict[int, str] = {}
        self._response: ModelResponse | None = None

    async def observe(
        self, _context: RunContext, events: AsyncIterable[AgentStreamEvent]
    ) -> None:
        self._output_ids.clear()
        self._committed_ids.clear()
        self._response = None
        preview = self._preview_for(events)
        try:
            await self._consume(events, preview)
            if isinstance(events, AgentStream):
                self._response = events.response
        finally:
            if preview is not None:
                preview.clear()

    def final_output_ids(self, response: ModelResponse) -> tuple[str, ...]:
        # The SDK preserves the response timestamp across snapshots and history.
        if self._response is None or self._response.timestamp != response.timestamp:
            return ()
        indices = [
            index
            for index, part in enumerate(response.parts)
            if isinstance(part, TextPart) and part.content.strip()
        ]
        if any(index not in self._committed_ids for index in indices):
            return ()
        return tuple(self._committed_ids[index] for index in indices)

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
        async for event in events:
            if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                self._output_ids[event.index] = str(uuid4())
            if preview is not None:
                if isinstance(event, (PartStartEvent, PartDeltaEvent)):
                    preview.update(event.index, self._output_ids.get(event.index))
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
                    if part.content.strip():
                        output_id = self._output_ids.get(event.index) or str(uuid4())
                        await self._observer.on_event(
                            TextGenerated(part.content, output_id)
                        )
                        self._committed_ids[event.index] = output_id
                    if preview is not None:
                        preview.finish(event.index)

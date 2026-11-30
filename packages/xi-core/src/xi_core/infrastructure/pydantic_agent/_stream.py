from collections.abc import AsyncIterable, Awaitable, Callable

from pydantic_ai.messages import (
    AgentStreamEvent,
    EnqueuedMessagesEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartDeltaEvent,
    PartEndEvent,
    PartStartEvent,
    TextPart,
    ToolCallPart,
)

from ...application.run import AgentText, ModelToolResponse
from ._generation_preview import StreamingResponsePreview
from ._tool_detail import tool_detail


async def observe_stream(
    events: AsyncIterable[AgentStreamEvent],
    observe: Callable[[AgentText | ModelToolResponse], Awaitable[None]],
    *,
    preview: StreamingResponsePreview | None,
    delivered: Callable[[str], Awaitable[None]] | None,
    accepted: set[str],
    proposed: dict[str, ToolCallPart],
) -> None:
    async for event in events:
        if preview is not None:
            if isinstance(event, (PartStartEvent, PartDeltaEvent)):
                preview.index = event.index
            elif isinstance(event, PartEndEvent) and preview.index == event.index:
                preview.index = None
        if isinstance(event, EnqueuedMessagesEvent):
            if delivered is not None:
                await delivered(event.enqueue_id)
        elif isinstance(event, FunctionToolCallEvent):
            part = event.part
            proposed[part.tool_call_id] = part
        elif isinstance(event, FunctionToolResultEvent):
            part = event.part
            call = proposed.pop(part.tool_call_id, None)
            if part.tool_call_id in accepted:
                accepted.remove(part.tool_call_id)
            elif call is not None:
                await observe(
                    ModelToolResponse(
                        call.tool_name,
                        call.tool_call_id,
                        tool_detail(call.args),
                        "success" if part.outcome == "success" else "failed",
                        tool_detail(part.content),
                    )
                )
        elif isinstance(event, PartEndEvent) and isinstance(event.part, TextPart):
            if event.part.content.strip():
                await observe(AgentText(event.part.content))

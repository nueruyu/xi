import json
from collections.abc import AsyncIterable, Awaitable, Callable

from pydantic_ai.messages import (
    AgentStreamEvent,
    EnqueuedMessagesEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartEndEvent,
    TextPart,
)

from ...application.run import AgentText, Observe, ToolCall, ToolOutput


async def observe_stream(
    events: AsyncIterable[AgentStreamEvent],
    observe: Observe,
    *,
    delivered: Callable[[str], Awaitable[None]] | None,
) -> None:
    async for event in events:
        if isinstance(event, EnqueuedMessagesEvent):
            if delivered is not None:
                await delivered(event.enqueue_id)
        elif isinstance(event, FunctionToolCallEvent):
            arguments = json.dumps(event.part.args, ensure_ascii=False, default=str)
            await observe(ToolCall(event.part.tool_name, arguments))
        elif isinstance(event, FunctionToolResultEvent):
            await observe(
                ToolOutput(event.part.tool_name, str(event.part.content)[:120_000])
            )
        elif isinstance(event, PartEndEvent) and isinstance(event.part, TextPart):
            if event.part.content.strip():
                await observe(AgentText(event.part.content))

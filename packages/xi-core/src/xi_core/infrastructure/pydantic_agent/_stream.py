from collections.abc import AsyncIterable, Awaitable, Callable

from pydantic_ai.messages import (
    AgentStreamEvent,
    EnqueuedMessagesEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartEndEvent,
    TextPart,
    ToolCallPart,
)

from ...application.run import AgentText, Observe, ToolCall, ToolError, ToolOutput
from ._tool_detail import tool_detail
from ._tool_execution import WAIT_TOOL


async def observe_stream(
    events: AsyncIterable[AgentStreamEvent],
    observe: Observe,
    *,
    delivered: Callable[[str], Awaitable[None]] | None,
    accepted: Callable[[str], Awaitable[bool]],
    proposed: dict[str, ToolCallPart],
) -> None:
    async for event in events:
        if isinstance(event, EnqueuedMessagesEvent):
            if delivered is not None:
                await delivered(event.enqueue_id)
        elif isinstance(event, FunctionToolCallEvent):
            part = event.part
            if part.tool_name == WAIT_TOOL:
                await observe(
                    ToolCall(part.tool_name, tool_detail(part.args), part.tool_call_id)
                )
            else:
                proposed[part.tool_call_id] = part
        elif isinstance(event, FunctionToolResultEvent):
            part = event.part
            call = proposed.pop(part.tool_call_id, None)
            if part.tool_name != WAIT_TOOL and await accepted(part.tool_call_id):
                # Accepted executions publish their own call and final result.
                continue
            if call is not None:
                await observe(
                    ToolCall(call.tool_name, tool_detail(call.args), call.tool_call_id)
                )
            detail = tool_detail(part.content)
            if part.outcome == "success":
                await observe(ToolOutput(part.tool_name, detail, part.tool_call_id))
            else:
                await observe(ToolError(part.tool_name, detail, part.tool_call_id))
        elif isinstance(event, PartEndEvent) and isinstance(event.part, TextPart):
            if event.part.content.strip():
                await observe(AgentText(event.part.content))

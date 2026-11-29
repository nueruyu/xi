import json
from collections.abc import AsyncIterable, Awaitable, Callable
from typing import cast

from pydantic_ai.messages import (
    AgentStreamEvent,
    EnqueuedMessagesEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartEndEvent,
    TextPart,
    ToolReturn,
)

from ...application.run import AgentText, Observe, ToolCall, ToolError, ToolOutput


def tool_detail(value: object) -> str:
    def excerpt(text: str, limit: int) -> str:
        if len(text) <= limit:
            return text
        return text[: limit - 4096] + "\n[Output truncated]\n" + text[-4096:]

    if isinstance(value, ToolReturn):
        value = cast(ToolReturn[object], value).return_value
    if isinstance(value, str):
        return excerpt(value, 120_000)
    if (
        isinstance(value, dict)
        and {"stdout", "stderr"} <= value.keys()
        and "exit_code" in value
    ):
        streams = cast(dict[str, object], value)
        return json.dumps(
            {
                "exit_code": streams["exit_code"],
                "stdout": excerpt(str(streams["stdout"]), 58_000),
                "stderr": excerpt(str(streams["stderr"]), 58_000),
            },
            ensure_ascii=False,
        )
    return excerpt(json.dumps(value, ensure_ascii=False, default=str), 120_000)


async def observe_stream(
    events: AsyncIterable[AgentStreamEvent],
    observe: Observe,
    *,
    delivered: Callable[[str], Awaitable[None]] | None,
    tracked: Callable[[str], bool],
) -> None:
    async for event in events:
        if isinstance(event, EnqueuedMessagesEvent):
            if delivered is not None:
                await delivered(event.enqueue_id)
        elif isinstance(event, FunctionToolCallEvent):
            arguments = event.part.args
            await observe(
                ToolCall(
                    event.part.tool_name,
                    tool_detail(arguments),
                    event.part.tool_call_id,
                )
            )
        elif isinstance(event, FunctionToolResultEvent):
            part = event.part
            if tracked(part.tool_call_id):
                # Tracked calls record their outcome when the tool actually finishes.
                continue
            detail = tool_detail(part.content)
            if part.outcome == "success":
                await observe(ToolOutput(part.tool_name, detail, part.tool_call_id))
            else:
                await observe(ToolError(part.tool_name, detail, part.tool_call_id))
        elif isinstance(event, PartEndEvent) and isinstance(event.part, TextPart):
            if event.part.content.strip():
                await observe(AgentText(event.part.content))

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, cast

from pydantic_ai import RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import (
    DataCapabilityPart,
    ModelMessage,
    ModelRequest,
    ModelRequestPart,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolResultSource,
    ToolReturnPart,
)
from pydantic_ai.models import ModelRequestContext

from .._observer import AgentObserver
from .._tool_output_summaries import ToolOutputSummaries
from .._tools import ToolExecutionManager
from ..events import ToolOutputSummarized

SUMMARY_TOOL_NAME = "summarize_tool_output"
SUMMARY_INSTRUCTIONS = (
    "Reduce the working context during normal work. Summarize completed results "
    "whose details will no longer help, or whose useful information is small "
    "relative to their size. For irrelevant results, record that no relevant "
    "information was found. Retain exact code and unresolved errors while needed. "
    "Preserve significant findings, limitations and references. Summarize only "
    "output you actually read, not omitted ranges. Use the execution ID from "
    "the result. Emit summaries alongside the next action or final answer, not "
    "as a separate step. Invalid or non-reducing summaries are ignored."
)

_ResultPart = ToolReturnPart | DataCapabilityPart[str]


def _result(part: ModelRequestPart) -> tuple[str, _ResultPart, str] | None:
    if isinstance(part, ToolReturnPart):
        if part.outcome not in {"success", "failed"} or part.files:
            return None
        return part.tool_call_id, part, part.model_response_str(wrap_if_error=False)
    if isinstance(part, DataCapabilityPart):
        capability = cast(DataCapabilityPart[Any], part)
        if (
            isinstance(capability.source, ToolResultSource)
            and capability.source.tool_call_id is not None
            and isinstance(capability.content, str)
        ):
            return (
                capability.source.tool_call_id,
                cast(DataCapabilityPart[str], capability),
                capability.content,
            )
    return None


def _size(part: _ResultPart) -> int:
    content = (
        part.model_response_str() if isinstance(part, ToolReturnPart) else part.content
    )
    return len(content.encode("utf-8"))


def _metadata(text: str, fields: tuple[str, ...]) -> dict[str, object] | None:
    try:
        value: object = json.loads(text)
    except ValueError:
        return None
    if not isinstance(value, dict):
        return None
    data = cast(dict[str, object], value)
    if not all(isinstance(data.get(field), str) for field in fields):
        return None
    return {key: item for key, item in data.items() if key not in fields}


@dataclass(frozen=True, slots=True)
class _OutputLocation:
    message_index: int
    part_index: int
    part: _ResultPart
    metadata: dict[str, object]

    def replacement(self, content: str) -> _ResultPart:
        data = {**self.metadata, "summary": content}
        if isinstance(self.part, ToolReturnPart):
            return replace(self.part, content=data)
        return replace(
            self.part,
            content=json.dumps(data, ensure_ascii=False, separators=(",", ":")),
        )


def _find_output(
    messages: list[ModelMessage], call_id: str, fields: tuple[str, ...]
) -> _OutputLocation | None:
    for message_index in range(len(messages) - 1, -1, -1):
        message = messages[message_index]
        if not isinstance(message, ModelRequest):
            continue
        for part_index, part in enumerate(message.parts):
            if isinstance(part, ToolReturnPart) and part.tool_call_id != call_id:
                continue
            if isinstance(part, DataCapabilityPart):
                capability = cast(DataCapabilityPart[Any], part)
                if (
                    not isinstance(capability.source, ToolResultSource)
                    or capability.source.tool_call_id != call_id
                ):
                    continue
                result = _result(capability)
            else:
                result = _result(part)
            if result is None or result[0] != call_id:
                continue
            metadata = _metadata(result[2], fields)
            if metadata is not None:
                return _OutputLocation(message_index, part_index, result[1], metadata)
    return None


class PydanticToolOutputSummaries:
    """Translate model summary directives and rewrite the SDK's working history."""

    def __init__(
        self,
        executions: ToolExecutionManager,
        observer: AgentObserver,
        fields: Mapping[str, tuple[str, ...]],
    ) -> None:
        self._executions = executions
        self._fields = fields
        self._summaries = ToolOutputSummaries(observer)

    def hooks(self) -> Hooks:
        return Hooks(after_model_request=self._after_request)

    async def summarize_tool_output(self, execution_id: str, summary: str) -> str:
        """Summarize an already delivered result alongside normal work."""
        # The response hook handles directives before tool dispatch. Only a
        # summary-only response needs a minimal acknowledgement to continue.
        return "Continue the task."

    def _mark_delivered(self, messages: list[ModelMessage]) -> None:
        executions = {
            item.call_id: item
            for item in self._executions.list_executions()
            if not item.pending and item.name in self._fields
        }
        # Results newly visible in this inference are after its last response.
        for message in reversed(messages):
            if isinstance(message, ModelResponse):
                break
            for part in message.parts:
                result = _result(part)
                if result is None:
                    continue
                execution = executions.get(result[0])
                if (
                    execution is not None
                    and _metadata(result[2], self._fields[execution.name]) is not None
                ):
                    self._summaries.mark_delivered(execution.id)

    async def _apply(self, ctx: RunContext, call: ToolCallPart) -> None:
        args = cast(dict[str, object], call.args_as_dict())
        execution_id, content = args.get("execution_id"), args.get("summary")
        if (
            not isinstance(execution_id, str)
            or not isinstance(content, str)
            or not self._summaries.eligible(execution_id)
        ):
            return
        execution = self._executions.get(execution_id)
        fields = self._fields.get(execution.name)
        if fields is None:
            return
        output = _find_output(ctx.messages, execution.call_id, fields)
        if output is None:
            return
        content = content.strip()
        replacement = output.replacement(content)
        if not await self._summaries.record(
            ToolOutputSummarized(
                execution.id,
                execution.call_id,
                execution.name,
                content,
                _size(output.part),
                _size(replacement),
                output.metadata,
            )
        ):
            return
        # Work with the current history, not a stale copy of the request.
        # The original result is already durable in the application observer.
        message = ctx.messages[output.message_index]
        if isinstance(message, ModelRequest):
            parts = list(message.parts)
            parts[output.part_index] = replacement
            ctx.messages[output.message_index] = replace(message, parts=parts)

    async def _after_request(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        self._mark_delivered(request_context.messages)
        directives = [
            part
            for part in response.parts
            if isinstance(part, ToolCallPart) and part.tool_name == SUMMARY_TOOL_NAME
        ]
        if not directives:
            return response
        for directive in directives:
            await self._apply(ctx, directive)
        parts = [part for part in response.parts if part not in directives]
        if not any(
            isinstance(part, ToolCallPart)
            or (isinstance(part, TextPart) and bool(part.content.strip()))
            for part in parts
        ):
            # Do not end a run just because the model emitted only summaries.
            # Keep one balanced, tiny exchange without retaining any summary text.
            parts.append(
                replace(directives[0], args={"execution_id": "", "summary": ""})
            )
        return replace(response, parts=parts)

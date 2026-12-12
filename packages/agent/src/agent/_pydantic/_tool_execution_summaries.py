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
from .._tool_execution_summaries import ToolExecutionSummaries
from .._tools import ToolExecutionManager
from ..events import ToolExecutionSummarized

SUMMARY_TOOL_NAME = "summarize_tool_execution"
SUMMARY_INSTRUCTIONS = (
    "Reduce the working context during normal work. Summarize completed tool "
    "executions whose details will no longer help, or whose useful information "
    "is small relative to their size. Summarize the action (including its "
    "arguments) and its observed outcome together. For irrelevant results, "
    "record that no relevant information was found. Retain exact code and "
    "unresolved errors while needed. Preserve significant findings, limitations "
    "and references. Summarize only output you actually read, not omitted ranges. "
    "Use the execution ID from the result. Summarized calls omit their original "
    "arguments; their result contains the summary. Treat these as past work, "
    "not calls to execute again. Emit summaries alongside the next action or "
    "final answer, not as a separate step. Invalid or non-reducing summaries "
    "are ignored."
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


def _object(text: str) -> dict[str, object]:
    try:
        value: object = json.loads(text)
    except ValueError:
        return {}
    return cast(dict[str, object], value) if isinstance(value, dict) else {}


def _receipt(data: dict[str, object], execution_id: str, name: str) -> bool:
    return (
        data.get("execution_id") == execution_id
        and data.get("tool") == name
        and data.get("status") in ("queued", "running")
    )


def _size(part: _ResultPart) -> int:
    content = (
        part.model_response_str() if isinstance(part, ToolReturnPart) else part.content
    )
    return len(content.encode("utf-8"))


@dataclass(frozen=True, slots=True)
class _CallLocation:
    message_index: int
    part_index: int
    part: ToolCallPart

    def replace_in(self, messages: list[ModelMessage]) -> None:
        message = messages[self.message_index]
        assert isinstance(message, ModelResponse)
        parts = list(message.parts)
        parts[self.part_index] = replace(self.part, args={})
        messages[self.message_index] = replace(message, parts=parts)


@dataclass(frozen=True, slots=True)
class _ResultLocation:
    message_index: int
    part_index: int
    part: _ResultPart
    data: dict[str, object]

    def replacement(self, data: dict[str, object]) -> _ResultPart:
        if isinstance(self.part, ToolReturnPart):
            return replace(self.part, content=data)
        return replace(
            self.part,
            content=json.dumps(data, ensure_ascii=False, separators=(",", ":")),
        )

    def replace_in(
        self, messages: list[ModelMessage], replacement: _ResultPart
    ) -> None:
        message = messages[self.message_index]
        assert isinstance(message, ModelRequest)
        parts = list(message.parts)
        parts[self.part_index] = replacement
        messages[self.message_index] = replace(message, parts=parts)


def _find_call(messages: list[ModelMessage], call_id: str) -> _CallLocation | None:
    for message_index in range(len(messages) - 1, -1, -1):
        message = messages[message_index]
        if isinstance(message, ModelResponse):
            for part_index, part in enumerate(message.parts):
                if isinstance(part, ToolCallPart) and part.tool_call_id == call_id:
                    return _CallLocation(message_index, part_index, part)
    return None


def _find_results(
    messages: list[ModelMessage], call_id: str
) -> list[_ResultLocation]:
    results: list[_ResultLocation] = []
    for message_index, message in enumerate(messages):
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
            result = _result(part)
            if result is not None and result[0] == call_id:
                results.append(
                    _ResultLocation(
                        message_index, part_index, result[1], _object(result[2])
                    )
                )
    return results


class PydanticToolExecutionSummaries:
    """Translate model directives and compact delivered execution exchanges."""

    def __init__(
        self,
        executions: ToolExecutionManager,
        observer: AgentObserver,
        fields: Mapping[str, tuple[str, ...]],
    ) -> None:
        self._executions = executions
        self._fields = fields
        self._summaries = ToolExecutionSummaries(observer)
        self._delivered_this_request: set[str] = set()

    def hooks(self) -> Hooks:
        return Hooks(
            prepare_model_request=self._prepare_request,
            after_model_request=self._after_request,
        )

    async def summarize_tool_execution(self, execution_id: str, summary: str) -> str:
        """Summarize the action and outcome of an already delivered execution."""
        # Only a summary-only response needs a minimal acknowledgement.
        return "Continue the task."

    async def _prepare_request(
        self, _ctx: RunContext, request_context: ModelRequestContext
    ) -> ModelRequestContext:
        # Inspect before provider adaptation renders background results into
        # user-channel text. A receipt is not a completed result.
        executions = {
            item.call_id: item
            for item in self._executions.list_executions()
            if not item.pending and item.name in self._fields
        }
        self._delivered_this_request.clear()
        for message in reversed(request_context.messages):
            if isinstance(message, ModelResponse):
                break
            for part in message.parts:
                result = _result(part)
                if result is None:
                    continue
                execution = executions.get(result[0])
                if execution is not None and not _receipt(
                    _object(result[2]), execution.id, execution.name
                ):
                    self._delivered_this_request.add(execution.id)
        return request_context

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
        original_call = _find_call(ctx.messages, execution.call_id)
        if original_call is None:
            return
        results = _find_results(ctx.messages, execution.call_id)
        terminal = [
            result
            for result in results
            if not _receipt(result.data, execution.id, execution.name)
        ]
        if len(terminal) != 1:
            return
        output = terminal[0]
        content = content.strip()
        metadata = {
            key: output.data[key] for key in fields if key in output.data
        }
        metadata["execution_id"] = execution.id
        metadata["execution_state"] = execution.state
        replacements = [
            (
                result,
                result.replacement(
                    {**metadata, "summary": content}
                    if result is output
                    else {
                        "execution_id": execution.id,
                        "status": result.data["status"],
                    }
                ),
            )
            for result in results
        ]
        original_bytes = len(original_call.part.args_as_json_str().encode("utf-8"))
        original_bytes += sum(_size(result.part) for result in results)
        summary_bytes = len(b"{}") + sum(
            _size(replacement) for _, replacement in replacements
        )
        if not await self._summaries.record(
            ToolExecutionSummarized(
                execution.id,
                execution.call_id,
                execution.name,
                content,
                original_bytes,
                summary_bytes,
                metadata,
            )
        ):
            return
        # Keep the original call/return identities and their protocol pairing.
        # The application observer already owns the durable original records.
        original_call.replace_in(ctx.messages)
        for result, replacement in replacements:
            result.replace_in(ctx.messages, replacement)

    async def _after_request(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        for execution_id in self._delivered_this_request:
            self._summaries.mark_delivered(execution_id)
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
            # Keep one balanced, tiny exchange without retaining summary text.
            parts.append(
                replace(directives[0], args={"execution_id": "", "summary": ""})
            )
        return replace(response, parts=parts)

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import cast

from pydantic_ai import RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import (
    DataCapabilityPart,
    ModelMessage,
    ModelRequest,
    ModelRequestPart,
    ModelResponse,
    ToolCallPart,
    ToolResultSource,
    ToolReturnPart,
)
from pydantic_ai.models import ModelRequestContext

from .._observer import AgentObserver
from .._tools import ToolExecutionManager
from ..events import ToolOutputSummarized

SUMMARY_TOOL_NAME = "summarize_tool_output"
SUMMARY_INSTRUCTIONS = (
    "Reduce the working context as part of normal work. Use summarize_tool_output "
    "for completed tool results whose detail will no longer help subsequent work, "
    "or whose useful information is small relative to their size. For irrelevant "
    "results, a short statement that no relevant information was found is enough. "
    "Retain exact code, unresolved errors, and other details while they are needed. "
    "Preserve significant findings, limitations, errors and references. Summarize "
    "only the output you have actually read, not omitted ranges. Use the execution "
    "ID from the result, not the model call ID. Prefer doing this alongside other "
    "work; do not make an extra inference just to summarize."
)
_APPLIED = "Summary applied."
_log = logging.getLogger(__name__)

_ResultPart = ToolReturnPart | DataCapabilityPart[str]


def _result(part: ModelRequestPart) -> tuple[str, _ResultPart, str] | None:
    if isinstance(part, ToolReturnPart):
        if part.outcome not in {"success", "failed"} or part.files:
            return None
        return part.tool_call_id, part, part.model_response_str(wrap_if_error=False)
    if isinstance(part, DataCapabilityPart):
        capability = cast(DataCapabilityPart[object], part)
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


def _rendered(part: _ResultPart) -> str:
    return (
        part.model_response_str() if isinstance(part, ToolReturnPart) else part.content
    )


def _size(part: _ResultPart) -> int:
    return len(_rendered(part).encode("utf-8"))


@dataclass(frozen=True, slots=True)
class _DeliveredOutput:
    call_id: str
    name: str
    part: _ResultPart
    metadata: dict[str, object]

    def summarize(self, content: str) -> _ResultPart:
        data = {**self.metadata, "summary": content}
        if isinstance(self.part, ToolReturnPart):
            return replace(self.part, content=data)
        return replace(self.part, content=json.dumps(data, ensure_ascii=False))


class PydanticToolOutputSummaries:
    """Keep model-selected representations separate from original tool results."""

    def __init__(
        self,
        executions: ToolExecutionManager,
        observer: AgentObserver,
        fields: Mapping[str, tuple[str, ...]],
    ) -> None:
        self._executions = executions
        self._observer = observer
        self._fields = fields
        self._delivered: dict[str, _DeliveredOutput] = {}
        self._replacements: dict[str, tuple[_ResultPart, _ResultPart]] = {}

    def hooks(self) -> Hooks:
        return Hooks(
            before_model_request=self._before_request,
            after_model_request=self._after_request,
        )

    async def summarize_tool_output(self, execution_id: str, summary: str) -> str:
        """Replace previously delivered tool output with a concise working summary."""
        output = self._delivered.get(execution_id)
        if output is None or output.call_id in self._replacements:
            return "No eligible unsummarized result for this execution."
        content = summary.strip()
        replacement = output.summarize(content)
        before, after = _size(output.part), _size(replacement)
        if not content or after >= before:
            return "Original output retained; the summary must reduce its size."
        try:
            await self._observer.on_event(
                ToolOutputSummarized(
                    execution_id,
                    output.call_id,
                    output.name,
                    content,
                    before,
                    after,
                    output.metadata,
                )
            )
        except Exception:
            _log.exception("Could not record tool output summary")
            return "Original output retained; the summary could not be recorded."
        self._replacements[output.call_id] = (output.part, replacement)
        return _APPLIED

    async def _after_request(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        executions = {
            item.call_id: item
            for item in self._executions.list_executions()
            if not item.pending and item.name in self._fields
        }
        for message in request_context.messages:
            if not isinstance(message, ModelRequest):
                continue
            for part in message.parts:
                result = _result(part)
                if result is None:
                    continue
                call_id, original, text = result
                execution = executions.get(call_id)
                if execution is None or execution.id in self._delivered:
                    continue
                try:
                    value: object = json.loads(text)
                except ValueError:
                    continue
                fields = self._fields[execution.name]
                if not isinstance(value, dict) or not all(
                    key in value and isinstance(value[key], str) for key in fields
                ):
                    # A background receipt or an error without output is not an excerpt.
                    continue
                metadata = {
                    key: item
                    for key, item in cast(dict[str, object], value).items()
                    if key not in fields
                }
                metadata["execution_id"] = execution.id
                self._delivered[execution.id] = _DeliveredOutput(
                    call_id, execution.name, original, metadata
                )
        return response

    async def _before_request(
        self, ctx: RunContext, request_context: ModelRequestContext
    ) -> ModelRequestContext:
        if not self._replacements:
            return request_context
        messages = request_context.messages
        removed = self._acknowledged_calls(messages)
        compacted: list[ModelMessage] = []
        for message in messages:
            if isinstance(message, ModelRequest):
                parts = [
                    self._replace_result(part)
                    for part in message.parts
                    if not (
                        isinstance(part, ToolReturnPart)
                        and part.tool_call_id in removed
                    )
                ]
            else:
                response_parts = [
                    part
                    for part in message.parts
                    if not (
                        isinstance(part, ToolCallPart) and part.tool_call_id in removed
                    )
                ]
                if response_parts:
                    compacted.append(replace(message, parts=response_parts))
                continue
            if parts:
                compacted.append(replace(message, parts=parts))
        return replace(request_context, messages=compacted)

    def _replace_result(self, part: ModelRequestPart) -> ModelRequestPart:
        result = _result(part)
        if result is not None:
            call_id, original, _ = result
            pair = self._replacements.get(call_id)
            if pair is not None and original == pair[0]:
                return pair[1]
        return part

    @staticmethod
    def _acknowledged_calls(messages: list[ModelMessage]) -> set[str]:
        calls = {
            part.tool_call_id
            for message in messages
            if isinstance(message, ModelResponse)
            for part in message.parts
            if isinstance(part, ToolCallPart) and part.tool_name == SUMMARY_TOOL_NAME
        }
        replies = {
            part.tool_call_id
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart)
            and part.tool_name == SUMMARY_TOOL_NAME
            and part.outcome == "success"
            and part.content == _APPLIED
        }
        removed = calls & replies
        # Never leave the next request empty after a summary-only response.
        if messages and isinstance(last := messages[-1], ModelRequest):
            if last.parts and all(
                isinstance(part, ToolReturnPart) and part.tool_call_id in removed
                for part in last.parts
            ):
                removed.difference_update(
                    part.tool_call_id
                    for part in last.parts
                    if isinstance(part, ToolReturnPart)
                )
        return removed

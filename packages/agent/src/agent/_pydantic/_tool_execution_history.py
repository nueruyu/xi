import json
from collections.abc import Sequence
from dataclasses import replace
from typing import Any, cast

from pydantic_ai.messages import (
    DataCapabilityPart,
    ModelMessage,
    ModelRequestPart,
    ModelResponse,
    ToolCallPart,
    ToolResultSource,
    ToolReturnPart,
)

from .._tools import ToolExecution
from ..events import ToolExecutionSummarized

_ResultPart = ToolReturnPart | DataCapabilityPart[str]


def _result(
    part: ModelRequestPart, call_id: str | None = None
) -> tuple[str, _ResultPart] | None:
    if isinstance(part, ToolReturnPart):
        if (
            (call_id is None or part.tool_call_id == call_id)
            and part.outcome in {"success", "failed"}
            and not part.files
        ):
            return part.tool_call_id, part
    elif isinstance(part, DataCapabilityPart):
        capability = cast(DataCapabilityPart[Any], part)
        source = capability.source
        if (
            isinstance(source, ToolResultSource)
            and source.tool_call_id is not None
            and (call_id is None or source.tool_call_id == call_id)
            and isinstance(capability.content, str)
        ):
            return source.tool_call_id, cast(DataCapabilityPart[str], capability)
    return None


def _receipt_status(part: _ResultPart, execution: ToolExecution) -> str | None:
    if not isinstance(part, ToolReturnPart):
        return None
    content: object = part.content
    if not isinstance(content, dict):
        return None
    data = cast(dict[str, object], content)
    status = data.get("status")
    if (
        data.get("execution_id") == execution.id
        and data.get("tool") == execution.name
        and isinstance(status, str)
        and status in ("queued", "running")
    ):
        return status
    return None


def delivered_execution_ids(
    messages: Sequence[ModelMessage], executions: Sequence[ToolExecution]
) -> set[str]:
    """Identify terminal results newly visible in an inference."""
    completed = {
        item.call_id: item
        for item in executions
        if not item.pending and not item.control
    }
    delivered: set[str] = set()
    for message in reversed(messages):
        if isinstance(message, ModelResponse):
            break
        for part in message.parts:
            result = _result(part)
            if result is None:
                continue
            call_id, output = result
            execution = completed.get(call_id)
            if execution is not None and _receipt_status(output, execution) is None:
                delivered.add(execution.id)
    return delivered


def _result_size(part: _ResultPart) -> int:
    content = (
        part.model_response_str() if isinstance(part, ToolReturnPart) else part.content
    )
    return len(content.encode("utf-8"))


def _replace_result(part: _ResultPart, data: dict[str, object]) -> _ResultPart:
    if isinstance(part, ToolReturnPart):
        return replace(part, content=data)
    return replace(
        part, content=json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    )


def compact_execution_history(
    messages: Sequence[ModelMessage], execution: ToolExecution, content: str
) -> tuple[ToolExecutionSummarized, dict[int, ModelMessage]] | None:
    """Prepare a copy-on-write history update without altering the original."""
    if execution.pending or execution.control:
        return None
    metadata: dict[str, object] = {
        "execution_id": execution.id,
        "execution_state": execution.state,
    }
    replacements: dict[int, ModelMessage] = {}
    original_bytes = summary_bytes = 0
    found_call = found_result = False
    for index, message in enumerate(messages):
        if isinstance(message, ModelResponse):
            parts = list(message.parts)
            for position, part in enumerate(message.parts):
                if (
                    not isinstance(part, ToolCallPart)
                    or part.tool_call_id != execution.call_id
                ):
                    continue
                if found_call:
                    return None
                found_call = True
                original_bytes += len(part.args_as_json_str().encode("utf-8"))
                compacted = replace(part, args={})
                summary_bytes += len(compacted.args_as_json_str().encode("utf-8"))
                parts[position] = compacted
            if parts != list(message.parts):
                replacements[index] = replace(message, parts=parts)
        else:
            request_parts = list(message.parts)
            for position, part in enumerate(message.parts):
                result = _result(part, execution.call_id)
                if result is None:
                    continue
                output = result[1]
                receipt = _receipt_status(output, execution)
                data: dict[str, object]
                if receipt is None:
                    if found_result:
                        return None
                    found_result = True
                    data = {**metadata, "summary": content}
                else:
                    data = {"execution_id": execution.id, "status": receipt}
                replacement = _replace_result(output, data)
                original_bytes += _result_size(output)
                summary_bytes += _result_size(replacement)
                request_parts[position] = replacement
            if request_parts != list(message.parts):
                replacements[index] = replace(message, parts=request_parts)
    if not (found_call and found_result):
        return None
    return (
        ToolExecutionSummarized(
            execution.id,
            execution.call_id,
            execution.name,
            content,
            original_bytes,
            summary_bytes,
            metadata,
        ),
        replacements,
    )

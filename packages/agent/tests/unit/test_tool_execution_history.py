import json
from dataclasses import replace

import pytest
from agent._pydantic._tool_execution_history import (
    compact_execution_history,
    delivered_execution_ids,
)
from agent._tools import ToolExecution
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolResultSource,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai_harness.background_tools import BackgroundToolResultPart


def _finished_execution() -> ToolExecution:
    return ToolExecution("execution", "call", "shell", {}, state="completed")


@pytest.mark.parametrize("background", [False, True])
def test_compaction_replaces_only_the_selected_execution(background: bool) -> None:
    execution = _finished_execution()
    original_command = "large command containing many arguments " * 50
    original_output = "large diagnostic output " * 50 if background else "ok"
    call = ToolCallPart("shell", {"command": original_command}, "call")
    unrelated_call = ToolCallPart("shell", {"command": "other"}, "other")
    answer = TextPart("Work continues")
    unrelated_result = ToolReturnPart("shell", "unrelated output", "other")
    metadata = {"execution_id": execution.id, "execution_state": execution.state}
    content = "Ran diagnostics and found a missing file."
    expected_result = {**metadata, "summary": content}
    original_bytes = len(call.args_as_json_str().encode())
    summary_bytes = len(b"{}")
    prompt = ModelRequest(parts=[UserPromptPart("Inspect")])
    response = ModelResponse(parts=[answer, call, unrelated_call])
    messages: list[ModelMessage] = [prompt, response]
    if background:
        receipt = ToolReturnPart(
            "shell",
            {"execution_id": execution.id, "tool": "shell", "status": "running"},
            "call",
        )
        original_bytes += len(receipt.model_response_str().encode())
        compact_receipt = replace(
            receipt, content={"execution_id": execution.id, "status": "running"}
        )
        summary_bytes += len(compact_receipt.model_response_str().encode())
        messages.append(ModelRequest(parts=[receipt, unrelated_result]))
        result = BackgroundToolResultPart(
            content=original_output,
            source=ToolResultSource(tool_name="shell", tool_call_id="call"),
            tool_name="shell",
            tool_call_id="call",
        )
        original_bytes += len(original_output.encode())
        compact_result = replace(
            result,
            content=json.dumps(
                expected_result, ensure_ascii=False, separators=(",", ":")
            ),
        )
        summary_bytes += len(compact_result.content.encode())
        messages.append(ModelRequest(parts=[result]))
    else:
        result = ToolReturnPart("shell", original_output, "call")
        original_bytes += len(result.model_response_str().encode())
        compact_result = replace(result, content=expected_result)
        summary_bytes += len(compact_result.model_response_str().encode())
        messages.append(ModelRequest(parts=[result, unrelated_result]))

    prepared = compact_execution_history(messages, execution, content)
    assert prepared is not None
    summary, updates = prepared
    assert summary.execution_id == execution.id
    assert summary.content == content
    assert summary.metadata == metadata
    assert summary.original_bytes == original_bytes
    assert summary.summary_bytes == summary_bytes
    assert summary_bytes < original_bytes
    assert 0 not in updates
    assert updates[1] == replace(
        response, parts=[answer, replace(call, args={}), unrelated_call]
    )
    if background:
        assert updates[2] == replace(
            messages[2], parts=[compact_receipt, unrelated_result]
        )
        assert updates[3] == replace(messages[3], parts=[compact_result])
    else:
        assert updates[2] == replace(
            messages[2], parts=[compact_result, unrelated_result]
        )
    # Preparing a summary must not mutate the recorded arguments or result.
    assert response.parts[1] == call
    assert call.args == {"command": original_command}
    assert result.content == original_output


def test_only_delivered_terminal_results_are_eligible() -> None:
    finished = _finished_execution()
    running = ToolExecution("running", "running-call", "shell", {}, state="running")
    receipt = ToolReturnPart(
        "shell",
        {"execution_id": finished.id, "tool": "shell", "status": "running"},
        finished.call_id,
    )
    terminal = ToolReturnPart("shell", "finished", finished.call_id)
    request = ModelRequest(parts=[receipt])
    assert delivered_execution_ids([request], [finished]) == set()
    assert (
        delivered_execution_ids(
            [ModelRequest(parts=[terminal]), ModelResponse(parts=[TextPart("Later")])],
            [finished],
        )
        == set()
    )
    assert (
        delivered_execution_ids(
            [
                ModelRequest(
                    parts=[ToolReturnPart("shell", "progress", running.call_id)]
                )
            ],
            [running],
        )
        == set()
    )
    delayed = BackgroundToolResultPart(
        content="finished",
        source=ToolResultSource(tool_name="shell", tool_call_id=finished.call_id),
        tool_name="shell",
        tool_call_id=finished.call_id,
    )
    assert delivered_execution_ids(
        [request, ModelRequest(parts=[delayed])], [finished, running]
    ) == {finished.id}


@pytest.mark.parametrize("missing", ["call", "result"])
def test_incomplete_exchange_is_not_compacted(missing: str) -> None:
    execution = _finished_execution()
    messages: list[ModelMessage] = []
    if missing != "call":
        messages.append(
            ModelResponse(parts=[ToolCallPart("shell", {"command": "read"}, "call")])
        )
    if missing != "result":
        messages.append(ModelRequest(parts=[ToolReturnPart("shell", "result", "call")]))
    assert compact_execution_history(messages, execution, "summary") is None

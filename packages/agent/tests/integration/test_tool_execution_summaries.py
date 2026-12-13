import asyncio
import json
import logging
from collections.abc import AsyncIterator

import pytest
from agent import (
    Agent,
    AgentConfig,
    AgentObserver,
    AgentRequest,
    current_tool_execution,
)
from agent._pydantic._tool_execution_summaries import SUMMARY_TOOL_NAME
from agent.events import (
    AgentEvent,
    ToolExecutionFinished,
    ToolExecutionQueued,
    ToolExecutionSummarized,
)
from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel


class Observer(AgentObserver):
    def __init__(self) -> None:
        self.events: list[AgentEvent] = []

    async def on_event(self, event: AgentEvent) -> None:
        self.events.append(event)


@pytest.mark.parametrize("alongside_final", [False, True])
async def test_summary_directive_is_applied_during_normal_inference(
    alongside_final: bool,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="agent._pydantic._tool_execution_summaries")
    observer = Observer()
    original_command = "long command " * 100
    original_result = "verbose diagnostic " * 100
    summary = "Diagnostics identified a missing file."
    calls = 0

    async def shell(command: str) -> str:
        return original_result if command == original_command else "Checked"

    async def stream(
        messages: list[ModelMessage], _: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        nonlocal calls
        calls += 1
        if calls == 1:
            yield {
                0: DeltaToolCall(
                    name="shell", json_args=json.dumps({"command": original_command})
                )
            }
        elif calls == 2:
            execution = next(
                e for e in observer.events if isinstance(e, ToolExecutionQueued)
            )
            directive = DeltaToolCall(
                name=SUMMARY_TOOL_NAME,
                json_args=json.dumps(
                    {"execution_id": execution.execution_id, "summary": summary}
                ),
            )
            if alongside_final:
                yield "Done"
                yield {0: directive}
            else:
                yield {
                    0: directive,
                    1: DeltaToolCall(name="shell", json_args='{"command":"verify"}'),
                }
        else:
            history = ModelMessagesTypeAdapter.dump_json(messages).decode()
            assert summary in history
            assert original_command not in history
            assert original_result not in history
            yield "Done"

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = FunctionModel(stream_function=stream)
    result = await agent.run(
        AgentRequest("run", "session", "Inspect", summarize_tool_executions=True),
        tools=(shell,),
        observer=observer,
    )
    assert result == "Done"
    assert calls == (2 if alongside_final else 3)
    [recorded] = [e for e in observer.events if isinstance(e, ToolExecutionSummarized)]
    completed = next(e for e in observer.events if isinstance(e, ToolExecutionFinished))
    assert recorded.execution_id == completed.execution_id
    assert completed.result == original_result
    messages = [record.getMessage() for record in caplog.records]
    assert any("directives=0 accepted=0 rejected=0" in m for m in messages)
    assert any("directives=1 accepted=1 rejected=0" in m for m in messages)
    assert not any(original_result in m or original_command in m for m in messages)


async def test_background_summary_waits_for_actual_result(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="agent._pydantic._tool_execution_summaries")
    monkeypatch.setattr("agent._tools._execution_manager._INITIAL_WAIT_SECONDS", 0.0)
    observer = Observer()
    release = asyncio.Event()
    original_result = "background diagnostic " * 100
    requested_summary = False

    async def shell() -> dict[str, str]:
        await release.wait()
        return {
            "execution_id": current_tool_execution().execution_id,
            "output": original_result,
        }

    async def stream(
        messages: list[ModelMessage], _: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        nonlocal requested_summary
        executions = [
            e
            for e in observer.events
            if isinstance(e, ToolExecutionQueued) and e.name == "shell"
        ]
        if not executions:
            yield {0: DeltaToolCall(name="shell", json_args="{}")}
            return
        execution_id = executions[0].execution_id
        history = ModelMessagesTypeAdapter.dump_json(messages).decode()
        if requested_summary:
            assert original_result not in history
            assert "background finding" in history
            yield "Done"
        elif original_result in history:
            requested_summary = True
            yield {
                0: DeltaToolCall(
                    name=SUMMARY_TOOL_NAME,
                    json_args=json.dumps(
                        {"execution_id": execution_id, "summary": "background finding"}
                    ),
                )
            }
        else:
            release.set()
            yield {
                0: DeltaToolCall(
                    name=SUMMARY_TOOL_NAME,
                    json_args=json.dumps(
                        {"execution_id": execution_id, "summary": "premature summary"}
                    ),
                ),
                1: DeltaToolCall(
                    name="wait_tools",
                    json_args=json.dumps({"execution_ids": [execution_id]}),
                ),
            }

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = FunctionModel(stream_function=stream)
    async with asyncio.timeout(10):
        result = await agent.run(
            AgentRequest("run", "session", "Inspect", summarize_tool_executions=True),
            tools=(shell,),
            observer=observer,
        )
    assert result == "Done"
    assert [
        e.content for e in observer.events if isinstance(e, ToolExecutionSummarized)
    ] == ["background finding"]
    [execution] = [
        e
        for e in observer.events
        if isinstance(e, ToolExecutionQueued) and e.name == "shell"
    ]
    assert any(
        f"run_id=run execution_id={execution.execution_id} reason=not_delivered"
        in r.getMessage()
        for r in caplog.records
    )
    assert any(
        "directives=1 accepted=0 rejected=1" in r.getMessage() for r in caplog.records
    )

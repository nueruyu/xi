import asyncio
import json
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from typing import Any, cast

import httpx2
import pytest
from agent import (
    Agent,
    AgentConfig,
    AgentObserver,
    AgentRequest,
    GenerationPreview,
    UserPrompt,
    UserPromptReceiver,
    current_tool_execution,
)
from agent.events import (
    AgentEvent,
    TextGenerated,
    ToolExecutionFinished,
    ToolExecutionQueued,
    ToolExecutionSummarized,
)
from openai import AsyncOpenAI
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRequestRejectedError
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    ModelResponsePart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models import (
    CompletedStreamedResponse,
    ModelRequestParameters,
    StreamedResponse,
)
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.models.test import TestModel as AgentTestModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai.settings import ModelSettings


class Receiver(UserPromptReceiver):
    async def receive(self) -> Sequence[UserPrompt]:
        return ()


class Observer(AgentObserver):
    def __init__(self) -> None:
        self.events: list[AgentEvent] = []

    async def on_event(self, event: AgentEvent) -> None:
        self.events.append(event)


async def test_plain_function_schema_and_execution() -> None:
    agent = Agent(AgentConfig("openai:test"))
    model = AgentTestModel(call_tools=["read_file"], custom_output_text="Done")
    agent._runner._model = model
    observer = Observer()
    received: list[str] = []

    async def read_file(path: str) -> str:
        """Read a workspace file."""
        received.append(path)
        return "file"

    result = await agent.run(
        AgentRequest("run", "conversation", "Read a file"),
        tools=(read_file,),
        observer=observer,
        prompt_receiver=Receiver(),
    )
    assert result == "Done"
    request = model.last_model_request_parameters
    assert request is not None
    tool = next(tool for tool in request.function_tools if tool.name == "read_file")
    assert tool.description == "Read a workspace file."
    assert set(tool.parameters_json_schema["properties"]) == {"path"}
    assert len(received) == 1
    [queued] = [e for e in observer.events if isinstance(e, ToolExecutionQueued)]
    [finished] = [e for e in observer.events if isinstance(e, ToolExecutionFinished)]
    assert queued.execution_id == finished.execution_id
    assert finished.outcome == "completed" and finished.result == "file"
    [answer] = [event for event in observer.events if isinstance(event, TextGenerated)]
    assert answer.output_id is not None


async def test_adjacent_text_parts_share_an_output_identity() -> None:
    class RepeatedTextModel(AgentTestModel):
        calls = 0

        @asynccontextmanager
        async def request_stream(
            self,
            messages: list[ModelMessage],
            model_settings: ModelSettings | None,
            model_request_parameters: ModelRequestParameters,
            run_context: RunContext[Any] | None = None,
        ) -> AsyncGenerator[StreamedResponse]:
            self.calls += 1
            parts = [TextPart("**Same"), TextPart("**")]
            response = ModelResponse(
                parts=[
                    *parts,
                    *(
                        [ToolCallPart("read_file", {"path": "a"})]
                        if self.calls == 1
                        else []
                    ),
                ],
                model_name=self.model_name,
            )
            yield CompletedStreamedResponse(
                response,
                model_request_parameters=model_request_parameters,
                replay_events=True,
            )

    async def read_file(path: str) -> str:
        return path

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = RepeatedTextModel()
    observer = Observer()
    result = await agent.run(
        AgentRequest("run", "conversation", "Read"),
        tools=(read_file,),
        observer=observer,
    )
    outputs = [e for e in observer.events if isinstance(e, TextGenerated)]
    assert [e.text for e in outputs] == ["**Same**", "**Same**"]
    first, second = outputs
    assert first.output_id is not None and second.output_id is not None
    assert first.output_id != second.output_id
    assert result == "**Same**"


async def test_preview_notification_failure_does_not_fail_inference() -> None:
    class FailingPreviewObserver(Observer):
        notifications = 0

        def on_preview(self, preview: GenerationPreview | None) -> None:
            self.notifications += 1
            raise RuntimeError("preview sink unavailable")

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = AgentTestModel(call_tools=[], custom_output_text="Done")
    observer = FailingPreviewObserver()
    result = await agent.run(
        AgentRequest("run", "conversation", "Answer"),
        tools=(),
        observer=observer,
        prompt_receiver=Receiver(),
    )
    assert result == "Done"
    assert observer.notifications > 0


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
@pytest.mark.parametrize("context", ["", "Previous decision: use blue."])
async def test_historical_context_preserves_provider_message_roles(
    provider: str, context: str
) -> None:
    requests: list[dict[str, object]] = []
    prompt = "Change the color to red."

    def capture(request: httpx2.Request) -> httpx2.Response:
        requests.append(json.loads(request.content))
        return httpx2.Response(
            400,
            json={"error": {"message": "Captured", "type": "invalid_request_error"}},
        )

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(capture)) as client:
        sdk_client = AsyncOpenAI(api_key="test", http_client=client)
        model = (
            OpenAIResponsesModel(
                "gpt-5.4", provider=OpenAIProvider(openai_client=sdk_client)
            )
            if provider == "openai"
            else OpenRouterModel(
                "openai/gpt-5.4", provider=OpenRouterProvider(openai_client=sdk_client)
            )
        )
        agent = Agent(AgentConfig(f"{provider}:{model.model_name}"))
        agent._runner._model = model
        with pytest.raises(ModelRequestRejectedError):
            await agent.run(
                AgentRequest("run", "session", prompt, "Work on the task.", context),
                tools=(),
                observer=Observer(),
                prompt_receiver=Receiver(),
            )
    assert len(requests) == 1
    payload = requests[0]
    messages = cast(
        list[dict[str, object]],
        payload["input" if provider == "openai" else "messages"],
    )
    turns = [
        message for message in messages if message.get("role") in ("user", "assistant")
    ]
    assert [turn["role"] for turn in turns] == (
        ["assistant", "user"] if context else ["user"]
    )
    assert turns[-1]["content"] == prompt
    if context:
        historical = str(turns[0]["content"])
        assert historical.startswith("Historical context (automatically")
        assert context in historical
        assert "Current user instructions supersede" in str(payload)
        assert context not in str(payload.get("instructions", ""))
        assert not any(
            context in str(message.get("content"))
            for message in messages
            if message.get("role") in ("system", "developer")
        )


@pytest.mark.parametrize("long_output", [True, False])
async def test_tool_summary_changes_only_subsequent_model_context(
    long_output: bool,
) -> None:
    observer = Observer()
    original_arguments = "original command " * 200
    original = "verbose diagnostic " * (100 if long_output else 1)
    compacted: list[ModelMessage] = []
    parameters: list[ModelRequestParameters] = []

    async def shell(command: str) -> dict[str, object]:
        return {
            "execution_id": current_tool_execution().execution_id,
            "exit_code": 7 if command == original_arguments else 0,
            "stdout": original if command == original_arguments else "ok",
            "stderr": "",
        }

    class SummaryModel(AgentTestModel):
        calls = 0

        @asynccontextmanager
        async def request_stream(
            self,
            messages: list[ModelMessage],
            model_settings: ModelSettings | None,
            model_request_parameters: ModelRequestParameters,
            run_context: RunContext[Any] | None = None,
        ) -> AsyncGenerator[StreamedResponse]:
            self.calls += 1
            returns = [
                part
                for message in messages
                if isinstance(message, ModelRequest)
                for part in message.parts
                if isinstance(part, ToolReturnPart)
            ]
            if self.calls == 1:
                response = ModelResponse(
                    parts=[ToolCallPart("shell", {"command": original_arguments})],
                    model_name=self.model_name,
                )
            elif self.calls == 2:
                assert any(original in str(part.content) for part in returns)
                first = next(
                    event
                    for event in observer.events
                    if isinstance(event, ToolExecutionQueued)
                )
                response = ModelResponse(
                    parts=[
                        ToolCallPart(
                            "summarize_tool_execution",
                            {
                                "execution_id": first.execution_id,
                                "summary": "Diagnostic finding",
                            },
                        ),
                        ToolCallPart("shell", {"command": "next"}),
                    ],
                    model_name=self.model_name,
                )
            else:
                assert self.calls == 3
                assert (
                    original_arguments
                    not in ModelMessagesTypeAdapter.dump_json(messages).decode()
                )
                compacted.extend(messages)
                parameters.append(model_request_parameters)
                assert all(original not in str(part.content) for part in returns)
                summarized = next(
                    part
                    for part in returns
                    if "Diagnostic finding" in str(part.content)
                )
                assert json.loads(summarized.model_response_str())["exit_code"] == 7
                assert not any(
                    part.tool_name == "summarize_tool_execution" for part in returns
                )
                response = ModelResponse(
                    parts=[TextPart("Done")], model_name=self.model_name
                )
            yield CompletedStreamedResponse(
                response,
                model_request_parameters=model_request_parameters,
                replay_events=True,
            )

    agent = Agent(AgentConfig("openai:test"))
    model = SummaryModel()
    agent._runner._model = model
    result = await agent.run(
        AgentRequest(
            "run",
            "session",
            "Inspect diagnostics",
            tool_summary_metadata_fields={"shell": ("exit_code",)},
        ),
        tools=(shell,),
        observer=observer,
    )
    assert result == "Done"
    assert model.calls == 3
    executions = [
        event for event in observer.events if isinstance(event, ToolExecutionFinished)
    ]
    assert len(executions) == 2
    assert original in str(executions[0].result)
    [first, _] = [
        event for event in observer.events if isinstance(event, ToolExecutionQueued)
    ]
    assert original_arguments in str(first.arguments)
    [summary] = [
        event for event in observer.events if isinstance(event, ToolExecutionSummarized)
    ]
    assert summary.execution_id == executions[0].execution_id
    assert summary.summary_bytes < summary.original_bytes

    [request_parameters] = parameters
    for provider in ("openai", "openrouter"):
        requests: list[dict[str, object]] = []

        def capture(request: httpx2.Request) -> httpx2.Response:
            requests.append(json.loads(request.content))
            return httpx2.Response(
                400,
                json={
                    "error": {"message": "Captured", "type": "invalid_request_error"}
                },
            )

        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(capture)
        ) as client:
            sdk_client = AsyncOpenAI(api_key="test", http_client=client)
            provider_model = (
                OpenAIResponsesModel(
                    "gpt-5.4", provider=OpenAIProvider(openai_client=sdk_client)
                )
                if provider == "openai"
                else OpenRouterModel(
                    "openai/gpt-5.4",
                    provider=OpenRouterProvider(openai_client=sdk_client),
                )
            )
            with pytest.raises(ModelRequestRejectedError):
                await provider_model.request(compacted, None, request_parameters)
        [payload] = requests
        key = "input" if provider == "openai" else "messages"
        sent = cast(list[dict[str, object]], payload[key])
        if provider == "openai":
            calls = {
                str(item["call_id"])
                for item in sent
                if item.get("type") == "function_call"
            }
            replies = {
                str(item["call_id"])
                for item in sent
                if item.get("type") == "function_call_output"
            }
        else:
            calls = {
                str(call["id"])
                for item in sent
                for call in cast(list[dict[str, object]], item.get("tool_calls") or [])
            }
            replies = {
                str(item["tool_call_id"]) for item in sent if item.get("role") == "tool"
            }
        assert calls == replies and len(calls) == 2
        assert "Diagnostic finding" in str(sent)
        assert original not in str(sent)
        assert original_arguments not in str(sent)
        assert "summarize_tool_execution" not in str(sent)


@pytest.mark.parametrize("alongside_final", [True, False])
async def test_summary_directives_do_not_retain_their_arguments(
    alongside_final: bool,
) -> None:
    observer = Observer()
    raw = "verbose " * 300
    rejected = "rejected " * 500

    async def shell(command: str) -> dict[str, object]:
        return {
            "execution_id": current_tool_execution().execution_id,
            "stdout": raw,
            "stderr": "",
            "exit_code": 0,
        }

    class DirectiveModel(AgentTestModel):
        calls = 0

        @asynccontextmanager
        async def request_stream(
            self,
            messages: list[ModelMessage],
            model_settings: ModelSettings | None,
            model_request_parameters: ModelRequestParameters,
            run_context: RunContext[Any] | None = None,
        ) -> AsyncGenerator[StreamedResponse]:
            self.calls += 1
            if self.calls == 1:
                parts: list[ModelResponsePart] = [
                    ToolCallPart("shell", {"command": "read"})
                ]
            elif self.calls == 2:
                execution = next(
                    event
                    for event in observer.events
                    if isinstance(event, ToolExecutionQueued)
                )
                parts = [
                    ToolCallPart(
                        "summarize_tool_execution",
                        {"execution_id": execution.execution_id, "summary": rejected},
                    ),
                    ToolCallPart(
                        "summarize_tool_execution",
                        {
                            "execution_id": execution.execution_id,
                            "summary": "unique summarized diagnostic",
                        },
                    ),
                ]
                if alongside_final:
                    parts.append(TextPart("Done"))
            else:
                assert self.calls == 3 and not alongside_final
                history = ModelMessagesTypeAdapter.dump_json(messages).decode()
                assert raw not in history and rejected not in history
                assert history.count("unique summarized diagnostic") == 1
                parts = [TextPart("Done")]
            yield CompletedStreamedResponse(
                ModelResponse(parts=parts, model_name=self.model_name),
                model_request_parameters=model_request_parameters,
                replay_events=True,
            )

    agent = Agent(AgentConfig("openai:test"))
    model = DirectiveModel()
    agent._runner._model = model
    result = await agent.run(
        AgentRequest(
            "run",
            "session",
            "Inspect",
            tool_summary_metadata_fields={"shell": ("exit_code",)},
        ),
        tools=(shell,),
        observer=observer,
    )
    assert result == "Done"
    assert model.calls == (2 if alongside_final else 3)
    assert sum(isinstance(e, ToolExecutionQueued) for e in observer.events) == 1
    assert [
        e.content for e in observer.events if isinstance(e, ToolExecutionSummarized)
    ] == ["unique summarized diagnostic"]


async def test_background_result_is_eligible_only_after_delivery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("agent._tools._execution_manager._INITIAL_WAIT_SECONDS", 0.0)
    observer = Observer()
    release = asyncio.Event()
    raw = "background diagnostic " * 100

    async def shell(command: str) -> dict[str, object]:
        await release.wait()
        return {
            "execution_id": current_tool_execution().execution_id,
            "stdout": raw,
            "stderr": "",
            "exit_code": 7,
        }

    class DeferredModel(AgentTestModel):
        calls = 0
        requested = False

        @asynccontextmanager
        async def request_stream(
            self,
            messages: list[ModelMessage],
            model_settings: ModelSettings | None,
            model_request_parameters: ModelRequestParameters,
            run_context: RunContext[Any] | None = None,
        ) -> AsyncGenerator[StreamedResponse]:
            self.calls += 1
            history = ModelMessagesTypeAdapter.dump_json(messages).decode()
            if self.calls == 1:
                parts: list[ModelResponsePart] = [
                    ToolCallPart(
                        "shell", {"command": "original background command " * 100}
                    )
                ]
            else:
                execution = next(
                    event
                    for event in observer.events
                    if isinstance(event, ToolExecutionQueued)
                )
                if self.requested:
                    assert raw not in history
                    assert "original background command " * 100 not in history
                    assert "background finding" in history
                    parts = [TextPart("Done")]
                elif raw in history:
                    self.requested = True
                    parts = [
                        ToolCallPart(
                            "summarize_tool_execution",
                            {
                                "execution_id": execution.execution_id,
                                "summary": "background finding",
                            },
                        )
                    ]
                else:
                    release.set()
                    parts = [
                        ToolCallPart(
                            "summarize_tool_execution",
                            {
                                "execution_id": execution.execution_id,
                                "summary": "premature summary",
                            },
                        ),
                        ToolCallPart(
                            "wait_tools",
                            {"execution_ids": [execution.execution_id]},
                        ),
                    ]
            yield CompletedStreamedResponse(
                ModelResponse(parts=parts, model_name=self.model_name),
                model_request_parameters=model_request_parameters,
                replay_events=True,
            )

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = DeferredModel()
    async with asyncio.timeout(10):
        result = await agent.run(
            AgentRequest(
                "run",
                "session",
                "Inspect",
                tool_summary_metadata_fields={"shell": ("exit_code",)},
            ),
            tools=(shell,),
            observer=observer,
        )
    assert result == "Done"
    assert [
        e.content for e in observer.events if isinstance(e, ToolExecutionSummarized)
    ] == ["background finding"]

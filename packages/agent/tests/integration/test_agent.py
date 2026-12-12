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
)
from agent.events import (
    AgentEvent,
    ModelRequestActivity,
    TextGenerated,
    ToolExecutionFinished,
    ToolExecutionQueued,
)
from openai import AsyncOpenAI
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRequestRejectedError
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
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
    assert [
        event.state if isinstance(event, ModelRequestActivity) else type(event).__name__
        for event in observer.events
        if isinstance(event, (ModelRequestActivity, ToolExecutionQueued, TextGenerated))
    ] == [
        "started",
        "completed",
        "ToolExecutionQueued",
        "started",
        "TextGenerated",
        "completed",
    ]


@pytest.mark.parametrize("outcome", ["failed", "cancelled"])
async def test_records_model_request_termination_before_first_token(
    outcome: str,
) -> None:
    requested = asyncio.Event()

    class UnavailableModel(AgentTestModel):
        @asynccontextmanager
        async def request_stream(
            self,
            messages: list[ModelMessage],
            model_settings: ModelSettings | None,
            model_request_parameters: ModelRequestParameters,
            run_context: RunContext[Any] | None = None,
        ) -> AsyncGenerator[StreamedResponse]:
            requested.set()
            if outcome == "failed":
                raise RuntimeError("provider unavailable")
            await asyncio.Future[None]()
            async with super().request_stream(
                messages, model_settings, model_request_parameters, run_context
            ) as response:
                yield response

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = UnavailableModel()
    observer = Observer()
    task = asyncio.create_task(
        agent.run(
            AgentRequest("run", "conversation", "Answer"), tools=(), observer=observer
        )
    )
    async with asyncio.timeout(5):
        await requested.wait()
        assert [
            e.state for e in observer.events if isinstance(e, ModelRequestActivity)
        ][0] == "started"
        if outcome == "cancelled":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            with pytest.raises(RuntimeError, match="provider unavailable"):
                await task
    assert [
        e.state for e in observer.events if isinstance(e, ModelRequestActivity)
    ] == [
        "started",
        outcome,
    ]


async def test_records_model_requests_without_streaming() -> None:
    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = AgentTestModel(call_tools=[], custom_output_text="Done")
    observer = Observer()
    result = await agent.run(
        AgentRequest("run", "conversation", "Answer"),
        observer=observer,
        stream_events=False,
    )
    assert result == "Done"
    assert [
        event.state
        for event in observer.events
        if isinstance(event, ModelRequestActivity)
    ] == ["started", "completed"]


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

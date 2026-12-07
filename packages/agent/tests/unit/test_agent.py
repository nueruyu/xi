from collections.abc import Sequence

from agent import (
    Agent,
    AgentConfig,
    AgentObserver,
    AgentRequest,
    GenerationPreview,
    UserPrompt,
    UserPromptReceiver,
)
from agent.events import AgentEvent, ToolExecutionFinished, ToolExecutionQueued
from pydantic_ai.models.test import TestModel as AgentTestModel


class Receiver(UserPromptReceiver):
    async def receive(self) -> Sequence[UserPrompt]:
        return ()


class Observer(AgentObserver):
    def __init__(self) -> None:
        self.events: list[AgentEvent] = []

    async def on_event(self, event: AgentEvent) -> None:
        self.events.append(event)

    def on_preview(self, preview: GenerationPreview | None) -> None:
        pass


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

    assert (
        await agent.run(
            AgentRequest("run", "conversation", "Read a file"),
            tools=(read_file,),
            observer=observer,
            prompt_receiver=Receiver(),
        )
        == "Done"
    )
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


async def test_preview_notification_failure_does_not_fail_inference() -> None:
    class FailingPreviewObserver(Observer):
        notifications = 0

        def on_preview(self, preview: GenerationPreview | None) -> None:
            self.notifications += 1
            raise RuntimeError("preview sink unavailable")

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = AgentTestModel(
        call_tools=[], custom_output_text="Done"
    )
    observer = FailingPreviewObserver()
    assert (
        await agent.run(
            AgentRequest("run", "conversation", "Answer"),
            tools=(),
            observer=observer,
            prompt_receiver=Receiver(),
        )
        == "Done"
    )
    assert observer.notifications > 0

from decimal import Decimal
from unittest.mock import create_autospec

from agent import Agent, AgentConfig
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage
from xi.application.run import RunObservationService
from xi.domain.run import RunId
from xi.infrastructure.agent_context._generate_summary import generate_summary


async def test_summary_output_retries_until_utf8_byte_limit_is_satisfied() -> None:
    requests = 0

    async def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal requests
        requests += 1
        output = (
            {"title": "Title", "content": "あ" * 4}
            if requests == 1
            else {"title": "Title", "content": "あ" * 3}
        )
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, output)],
            usage=RequestUsage(input_tokens=20, output_tokens=5, cost=Decimal("0.02")),
        )

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = FunctionModel(respond)
    summary = await generate_summary(
        agent,
        create_autospec(RunObservationService, instance=True),
        RunId("run"),
        "summary",
        "source",
        "Summarize briefly.",
        max_title_chars=5,
        max_summary_bytes=10,
    )

    assert summary.content == "あ" * 3
    assert len(summary.content.encode("utf-8")) == 9
    assert requests == 2


async def test_summary_output_retries_until_title_character_limit_is_satisfied() -> (
    None
):
    requests = 0

    async def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal requests
        requests += 1
        output = {
            "title": "Too long" if requests == 1 else "Title",
            "content": "Summary",
        }
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, output)],
            usage=RequestUsage(input_tokens=20, output_tokens=5, cost=Decimal("0.02")),
        )

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = FunctionModel(respond)
    summary = await generate_summary(
        agent,
        create_autospec(RunObservationService, instance=True),
        RunId("run"),
        "summary",
        "source",
        "Summarize briefly.",
        max_title_chars=5,
        max_summary_bytes=100,
    )

    assert summary.title == "Title"
    assert requests == 2

from decimal import Decimal
from unittest.mock import create_autospec

import pytest
from agent import Agent, AgentConfig
from pydantic import BaseModel
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage
from xi.application.run import RunObservationService
from xi.domain.run import RunId
from xi.infrastructure.agent_context._run_summarizer import _RunSummaryOutput
from xi.infrastructure.agent_context._session_summarizer import (
    _SessionSummaryOutput,
    _SessionTitleOutput,
)
from xi.infrastructure.agent_context._summary_inference import run_summary_inference


@pytest.mark.parametrize(
    ("output_type", "invalid", "valid"),
    [
        (
            _RunSummaryOutput,
            {"title": "Title", "content": "\u3042" * 1001},
            {"title": "Title", "content": "\u3042" * 1000},
        ),
        (
            _RunSummaryOutput,
            {"title": "x" * 61, "content": "Summary"},
            {"title": "x" * 60, "content": "Summary"},
        ),
        (
            _RunSummaryOutput,
            {"title": "First line\nSecond line", "content": "Summary"},
            {"title": "Title", "content": "Summary"},
        ),
        (
            _SessionSummaryOutput,
            {"content": "\u3042" * 601},
            {"content": "\u3042" * 600},
        ),
        (
            _SessionTitleOutput,
            {"title": "x" * 51},
            {"title": "x" * 50},
        ),
    ],
)
async def test_summary_inference_retries_invalid_output(
    output_type: type[BaseModel], invalid: dict[str, str], valid: dict[str, str]
) -> None:
    requests = 0

    async def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal requests
        requests += 1
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name, invalid if requests == 1 else valid
                )
            ],
            usage=RequestUsage(input_tokens=20, output_tokens=5, cost=Decimal("0.02")),
        )

    agent = Agent(AgentConfig("openai:test"))
    agent._runner._model = FunctionModel(respond)
    result = await run_summary_inference(
        agent,
        create_autospec(RunObservationService, instance=True),
        RunId("run"),
        "summary",
        "source",
        "Summarize briefly.",
        output_type=output_type,
    )

    assert result.model_dump() == valid
    assert requests == 2

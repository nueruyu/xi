import json
from typing import cast

import httpx2
import pytest
from agent._pydantic._tool_execution_history import compact_execution_history
from agent._tools import ToolExecution
from openai import AsyncOpenAI
from pydantic_ai.exceptions import ModelRequestRejectedError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.providers.openrouter import OpenRouterProvider


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
async def test_compacted_history_preserves_provider_call_return_pairing(
    provider: str,
) -> None:
    execution = ToolExecution("execution", "call", "shell", {}, state="completed")
    original_command = "long command " * 100
    original_result = "verbose diagnostic " * 100
    summary_text = "Diagnostic finding"
    messages: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("Inspect")]),
        ModelResponse(
            parts=[
                ToolCallPart("shell", {"command": original_command}, "call"),
                ToolCallPart("shell", {"command": "other"}, "other"),
            ]
        ),
        ModelRequest(
            parts=[
                ToolReturnPart("shell", original_result, "call"),
                ToolReturnPart("shell", "other result", "other"),
            ]
        ),
    ]
    prepared = compact_execution_history(messages, execution, summary_text)
    assert prepared is not None
    _, updates = prepared
    for index, message in updates.items():
        messages[index] = message
    requests: list[dict[str, object]] = []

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
        with pytest.raises(ModelRequestRejectedError):
            await model.request(messages, None, ModelRequestParameters())
    [payload] = requests
    sent = cast(
        list[dict[str, object]], payload["input" if provider == "openai" else "messages"]
    )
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
    assert calls == replies == {"call", "other"}
    assert summary_text in str(sent)
    assert original_command not in str(sent)
    assert original_result not in str(sent)

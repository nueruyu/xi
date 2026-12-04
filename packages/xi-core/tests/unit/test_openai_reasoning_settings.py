from pydantic_ai.models.openai import (
    OpenAIResponsesModel,
    OpenAIResponsesModelSettings,
)
from pydantic_ai.providers.openai import OpenAIProvider
from xi_core.infrastructure.pydantic_agent._agent import _openai_reasoning_settings


def test_reasoning_summary_is_limited_to_openai_responses_models() -> None:
    reasoning_5_4 = {
        "openai_reasoning_effort": "low",
        "openai_reasoning_summary": "auto",
    }
    summary_only = {"openai_reasoning_summary": "auto"}
    assert _openai_reasoning_settings("openai:gpt-5.4") == reasoning_5_4
    assert _openai_reasoning_settings("openai-responses:gpt-5.4") == reasoning_5_4
    assert _openai_reasoning_settings("azure-responses:gpt-5.4") == reasoning_5_4
    assert _openai_reasoning_settings("openai:gpt-5.5") == summary_only
    assert _openai_reasoning_settings("openai:gpt-5.4-pro") == summary_only
    assert _openai_reasoning_settings("openai:gpt-4o-mini") is None
    assert _openai_reasoning_settings("openai-chat:gpt-4o") is None
    assert _openai_reasoning_settings("anthropic:claude-sonnet") is None
    model = OpenAIResponsesModel("gpt-5.4", provider=OpenAIProvider(api_key="test"))
    assert _openai_reasoning_settings(model) == reasoning_5_4
    configured: OpenAIResponsesModelSettings = {
        "openai_reasoning_effort": "high",
        "openai_reasoning_summary": "concise",
    }
    configured_model = OpenAIResponsesModel(
        "gpt-5.5", provider=OpenAIProvider(api_key="test"), settings=configured
    )
    assert _openai_reasoning_settings(configured_model) is None

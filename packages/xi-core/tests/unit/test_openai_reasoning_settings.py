from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.providers.openai import OpenAIProvider
from xi_core.infrastructure.pydantic_agent._agent import _openai_reasoning_settings


def test_reasoning_summary_is_limited_to_openai_responses_models() -> None:
    expected = {"openai_reasoning_effort": "low", "openai_reasoning_summary": "auto"}
    assert _openai_reasoning_settings("openai:gpt-5.4") == expected
    assert _openai_reasoning_settings("openai-responses:gpt-5.4") == expected
    assert _openai_reasoning_settings("azure-responses:gpt-5.4") == expected
    assert _openai_reasoning_settings("openai:gpt-5.4-pro") == {
        "openai_reasoning_effort": "medium",
        "openai_reasoning_summary": "auto",
    }
    assert _openai_reasoning_settings("openai:gpt-4o-mini") is None
    assert _openai_reasoning_settings("openai-chat:gpt-4o") is None
    assert _openai_reasoning_settings("anthropic:claude-sonnet") is None
    model = OpenAIResponsesModel("gpt-5.4", provider=OpenAIProvider(api_key="test"))
    assert _openai_reasoning_settings(model) == expected

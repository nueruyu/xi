import pytest
from agent._pydantic._tool_execution_summaries import (
    SUMMARY_TOOL_NAME,
    separate_summary_directives,
)
from pydantic_ai.messages import (
    ModelResponse,
    ModelResponsePart,
    TextPart,
    ThinkingPart,
    ToolCallPart,
)


@pytest.mark.parametrize(
    "next_action",
    [TextPart("Done"), ToolCallPart("shell", {"command": "next"}, "next"), None],
)
def test_summary_directives_leave_only_the_next_action(
    next_action: ModelResponsePart | None,
) -> None:
    summary = ToolCallPart(
        SUMMARY_TOOL_NAME,
        {"execution_id": "execution", "summary": "finding"},
        "summary",
    )
    rejected = ToolCallPart(
        SUMMARY_TOOL_NAME,
        {"execution_id": "invalid", "summary": "irrelevant"},
        "invalid",
    )
    reasoning = ThinkingPart("Reasoning")
    ordinary_parts = [reasoning] if next_action is None else [reasoning, next_action]
    response = ModelResponse(parts=[*ordinary_parts, summary, rejected])
    directives, remaining = separate_summary_directives(response)
    assert directives == [summary, rejected]
    if next_action is not None:
        assert list(remaining.parts) == ordinary_parts
    else:
        assert list(remaining.parts) == [
            reasoning,
            ToolCallPart(
                SUMMARY_TOOL_NAME, {"execution_id": "", "summary": ""}, "summary"
            ),
        ]
    assert response.parts[-2:] == [summary, rejected]


def test_response_without_summary_directives_is_unchanged() -> None:
    response = ModelResponse(parts=[TextPart("Done")])
    directives, remaining = separate_summary_directives(response)
    assert not directives
    assert remaining is response

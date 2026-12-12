import pytest
from xi.domain.exceptions import ConflictError
from xi.domain.run import RunId
from xi.domain.tool_execution import (
    ToolExecution,
    ToolExecutionId,
    ToolExecutionSummary,
)


def test_tool_execution_preserves_original_details_when_summarized() -> None:
    queued = ToolExecution(
        ToolExecutionId("execution"), RunId("run"), "call", "shell", "{}"
    )
    summary = ToolExecutionSummary("finding", 100, 60, {"exit_code": 0})
    with pytest.raises(ConflictError):
        queued.summarize(summary)
    running = queued.start()
    with pytest.raises(ConflictError):
        running.start()
    completed = running.finish("completed", "original result")
    with pytest.raises(ConflictError):
        completed.finish("failed", "late failure")
    summarized = completed.summarize(summary)
    assert summarized.id == queued.id
    assert summarized.arguments == "{}"
    assert summarized.result == "original result"
    assert summarized.state == "completed"
    assert summarized.summary == summary
    with pytest.raises(ConflictError):
        summarized.summarize(summary)


@pytest.mark.parametrize(
    ("content", "size"), [("", 1), ("summary", 0), ("summary", 100)]
)
def test_tool_execution_summary_must_reduce_context(content: str, size: int) -> None:
    with pytest.raises(ConflictError):
        ToolExecutionSummary(content, 100, size, {})

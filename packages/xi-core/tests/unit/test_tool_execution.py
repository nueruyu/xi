import pytest
from xi_core.domain.exceptions import ConflictError
from xi_core.domain.tool_execution import (
    ToolConcurrency,
    ToolExecution,
    ToolExecutionId,
    ToolExecutionOutcome,
)


def test_execution_identity_survives_state_changes() -> None:
    first = ToolExecution(
        ToolExecutionId("first-lookup"), "web_search", ToolConcurrency.INDEPENDENT
    )
    second = ToolExecution(
        ToolExecutionId("second-lookup"), "web_search", ToolConcurrency.INDEPENDENT
    )
    assert first.id != second.id
    running = first.start()
    assert running.id == running.finish("completed").id == first.id
    assert running.name == first.name


@pytest.mark.parametrize("outcome", ["completed", "failed", "cancelled"])
def test_running_tool_finishes_once(outcome: ToolExecutionOutcome) -> None:
    queued = ToolExecution(
        ToolExecutionId("run-check"), "shell", ToolConcurrency.EXCLUSIVE_WORKSPACE
    )
    running = queued.start()
    assert queued.pending and running.pending
    with pytest.raises(ConflictError):
        running.start()
    settled = running.finish(outcome)
    assert settled.state == outcome and not settled.pending
    with pytest.raises(ConflictError):
        settled.start()
    with pytest.raises(ConflictError):
        settled.finish("cancelled")


def test_cancel_before_start() -> None:
    queued = ToolExecution(
        ToolExecutionId("run-edit"),
        "apply_patch",
        ToolConcurrency.EXCLUSIVE_WORKSPACE,
    )
    with pytest.raises(ConflictError):
        queued.finish("completed")
    cancelled = queued.finish("cancelled")
    assert cancelled.state == "cancelled"
    with pytest.raises(ConflictError):
        cancelled.start()

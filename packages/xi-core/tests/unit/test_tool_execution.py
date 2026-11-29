import pytest
from xi_core.domain.exceptions import ConflictError
from xi_core.domain.run import (
    RunId,
    ToolExecution,
    ToolExecutionId,
    ToolExecutionOutcome,
)


def test_call_identity_is_scoped_to_the_run() -> None:
    first = ToolExecution(ToolExecutionId(RunId("first"), "lookup"), "web_search")
    second = ToolExecution(ToolExecutionId(RunId("second"), "lookup"), "web_search")
    assert first.id != second.id
    running = first.start()
    assert running.id == running.finish("completed").id == first.id
    assert running.name == first.name


@pytest.mark.parametrize("outcome", ["completed", "failed", "cancelled"])
def test_running_tool_finishes_once(outcome: ToolExecutionOutcome) -> None:
    queued = ToolExecution(ToolExecutionId(RunId("run"), "check"), "shell")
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
    queued = ToolExecution(ToolExecutionId(RunId("run"), "edit"), "apply_patch")
    with pytest.raises(ConflictError):
        queued.finish("completed")
    cancelled = queued.finish("cancelled")
    assert cancelled.state == "cancelled"
    with pytest.raises(ConflictError):
        cancelled.start()

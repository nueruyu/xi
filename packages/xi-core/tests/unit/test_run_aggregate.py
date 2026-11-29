import pytest
from xi_core.domain.environment import EnvironmentId
from xi_core.domain.exceptions import ConflictError
from xi_core.domain.run import Instruction, InstructionId, Run, RunId, ToolAccess
from xi_core.domain.session import SessionId


def _instruction(identifier: str, prompt: str = "Do the work") -> Instruction:
    return Instruction(InstructionId(identifier), prompt, "2026-01-01T00:00:00Z")


def _queued() -> Run:
    return Run.queue(RunId("run"), SessionId("session"), _instruction("initial"))


def test_identifiers_compare_by_type_and_value() -> None:
    assert RunId("same") == RunId("same")
    assert (
        len(
            {
                EnvironmentId("same"),
                SessionId("same"),
                RunId("same"),
                InstructionId("same"),
            }
        )
        == 4
    )


def test_run_accepts_same_kind_of_instruction() -> None:
    running = _queued().start()
    first = _instruction("one", "  Open a pull request  ")
    second = _instruction("two", "Open a pull request")
    assert first.prompt == second.prompt
    run = running.accept_instruction(first).accept_instruction(second)
    assert run.pending_instructions() == [first, second]
    with pytest.raises(ConflictError, match="already accepted"):
        run.accept_instruction(first)

    delivered = run.record_delivery(first.id)
    assert delivered.pending_instructions() == [second]
    assert delivered.record_delivery(first.id) is delivered
    assert delivered.record_delivery(InstructionId("unknown")) is delivered


def test_stop_is_a_request_until_execution_has_settled() -> None:
    queued = _queued()
    with pytest.raises(ConflictError, match="not running"):
        queued.request_stop()
    with pytest.raises(ConflictError, match="no longer accepts"):
        queued.accept_instruction(_instruction("early"))

    running = queued.start()
    stopping = running.request_stop()
    assert stopping.stop_requested
    assert stopping.request_stop() is stopping
    with pytest.raises(ConflictError, match="no longer accepts"):
        stopping.accept_instruction(_instruction("late"))

    stopped = stopping.close("interrupted").run
    assert stopped.status == "stopped"
    assert stopped.request_stop() is stopped
    assert stopping.close("failed").run.status == "failed"
    assert stopping.close("process_lost").run.status == "interrupted"
    assert running.close("completed").run.status == "completed"
    with pytest.raises(ConflictError, match="queued"):
        stopped.start()


def test_run_admits_workspace_writers_in_order_and_allows_independent_work() -> None:
    run = _queued().start()
    run = run.accept_tool("a", "shell", ToolAccess.EXCLUSIVE_WORKSPACE)
    run = run.accept_tool("b", "apply_patch", ToolAccess.EXCLUSIVE_WORKSPACE)
    run = run.accept_tool("c", "web_search", ToolAccess.INDEPENDENT)
    first, second, search = (tool.id for tool in run.tools)
    assert run.admit_tool(second) == first
    run = run.admit_tool(first)
    assert isinstance(run, Run)
    assert run.admit_tool(second) == first
    run = run.admit_tool(search)
    assert isinstance(run, Run) and run.tool(search).state == "running"
    run, result = run.settle_tool(first, "completed", "tests passed")
    assert (result.id, result.name, result.detail) == (
        first,
        "shell",
        "tests passed",
    )
    run = run.admit_tool(second)
    assert isinstance(run, Run) and run.tool(second).state == "running"


def test_run_owns_admission_identity_and_finalization() -> None:
    from xi_core.domain.run import ToolExecutionId

    queued = _queued()
    with pytest.raises(ConflictError):
        queued.accept_tool("a", "shell", ToolAccess.EXCLUSIVE_WORKSPACE)
    run = queued.start().accept_tool("a", "shell", ToolAccess.EXCLUSIVE_WORKSPACE)
    id = run.tools[0].id
    with pytest.raises(ConflictError, match="already used"):
        run.accept_tool("a", "web_search", ToolAccess.INDEPENDENT)
    with pytest.raises(ConflictError, match="Unknown"):
        run.settle_tool(ToolExecutionId(RunId("another"), "a"), "failed", "wrong run")
    with pytest.raises(ConflictError, match="pending"):
        run.close("completed").run
    stopping = run.request_stop()
    with pytest.raises(ConflictError):
        stopping.accept_tool("b", "read_file", ToolAccess.INDEPENDENT)
    with pytest.raises(ConflictError):
        stopping.admit_tool(id)
    closure = stopping.close("interrupted")
    assert [(fact.id, fact.outcome) for fact in closure.settlements] == [
        (id, "cancelled")
    ]
    assert closure.run.status == "stopped" and not closure.run.pending_tools()


def test_workspace_writers_wait_for_their_nearest_unfinished_predecessor() -> None:
    run = _queued().start()
    for call_id in ("a", "b", "c"):
        run = run.accept_tool(call_id, "shell", ToolAccess.EXCLUSIVE_WORKSPACE)
    a, b, c = (tool.id for tool in run.tools)
    run = run.admit_tool(a)
    assert isinstance(run, Run)
    assert run.admit_tool(b) == a
    assert run.admit_tool(c) == b
    run, _ = run.settle_tool(b, "cancelled", "cancelled while waiting")
    assert run.admit_tool(c) == a
    run, _ = run.settle_tool(a, "failed", "command failed")
    started = run.admit_tool(c)
    assert isinstance(started, Run) and started.tool(c).state == "running"

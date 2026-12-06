import pytest
from xi.domain.environment import EnvironmentId
from xi.domain.exceptions import ConflictError
from xi.domain.run import Instruction, InstructionId, Run, RunId, RunSummary
from xi.domain.session import SessionId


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

    stopped = stopping.finish("interrupted")
    assert stopped.status == "stopped"
    assert stopped.request_stop() is stopped
    assert stopping.finish("failed").status == "failed"
    assert stopping.finish("process_lost").status == "interrupted"
    assert running.finish("completed").status == "completed"
    with pytest.raises(ConflictError, match="queued"):
        stopped.start()


def test_run_owns_summary_only_after_execution() -> None:
    queued = _queued()
    summary = RunSummary("Task title", "Recorded outcome.")
    for run in (queued, queued.start(), queued.cancel_queued()):
        assert not run.needs_summary
        with pytest.raises(ConflictError):
            run.with_summary(summary)
    finished = queued.start().finish("failed", "Provider unavailable")
    assert finished.needs_summary
    summarized = finished.with_summary(summary)
    assert summarized.summary == summary
    assert summarized.status == "failed"
    assert summarized.outcome_text == "Provider unavailable"
    assert not summarized.needs_summary

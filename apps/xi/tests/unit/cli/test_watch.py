import json

import pytest
from xi.application.history import SessionTimelineEntryDTO
from xi.presentation.cli._watch import print_event


def event(kind: str, text: str, detail: str | None = None) -> SessionTimelineEntryDTO:
    return SessionTimelineEntryDTO(
        id=1, run_id="run", kind=kind, text=text, detail=detail, repository=None
    )


@pytest.mark.parametrize("kind", ["tool_cancelled", "tool_interrupted"])
def test_prints_terminal_tool_details(
    kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    print_event(event(kind, "shell", "Execution ended."), False, "session")
    assert capsys.readouterr().out == f"[{kind}] shell\nExecution ended.\n"


def test_shell_output_preserves_lines_and_escapes_terminal_control_characters(
    capsys: pytest.CaptureFixture[str],
) -> None:
    detail = json.dumps(
        {"exit_code": 1, "stdout": "first\nsecond\n", "stderr": "bad\x1b[0m"}
    )
    print_event(event("tool_result", "shell", detail), False, "session")
    assert (
        "exit 1\nstdout:\nfirst\nsecond\nstderr:\nbad\\u001b[0m"
        in capsys.readouterr().out
    )


def test_only_approval_requests_print_a_decision_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    for item in (
        event("tool_call", "push"),
        event("tool_call", "external_job"),
        event("approval_requested", "Approval requested."),
    ):
        print_event(item, False, "s")
    output = capsys.readouterr().out
    assert output.count("xi approvals list s") == 1
    assert output.index("[approval_requested]") < output.index("xi approvals list s")

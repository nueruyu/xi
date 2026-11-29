import pytest
from xi_cli._watch import print_event
from xi_core.application.history import SessionTimelineEntryDTO


@pytest.mark.parametrize("kind", ["tool_cancelled", "tool_interrupted"])
def test_prints_terminal_tool_details(
    kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    event = SessionTimelineEntryDTO(
        id=1,
        run_id="run",
        kind=kind,
        text="shell",
        detail="Execution ended.",
        repository=None,
        tool_call_id="call",
    )
    print_event(event, False, "session")
    assert capsys.readouterr().out == f"[{kind}] shell\nExecution ended.\n"

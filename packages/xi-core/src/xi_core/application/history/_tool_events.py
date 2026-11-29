from typing import assert_never, get_args

from ...domain.run import ToolExecutionOutcome, ToolExecutionState


def settlement_kind(outcome: ToolExecutionOutcome) -> str:
    match outcome:
        case "completed":
            return "tool_result"
        case "failed":
            return "tool_error"
        case "cancelled":
            return "tool_cancelled"
        case "interrupted":
            return "tool_interrupted"
        case _:
            assert_never(outcome)


TOOL_EVENT_STATES: dict[str, ToolExecutionState] = {
    settlement_kind(outcome): outcome for outcome in get_args(ToolExecutionOutcome)
}
TOOL_EVENT_STATES.update(tool_call="queued", tool_started="running")

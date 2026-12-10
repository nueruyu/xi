from ._tool_events import TOOL_EVENT_STATES

ACTIVITY_BOUNDARY_KINDS = (
    "text",
    "completed",
    "follow_up_delivered",
    "approval_requested",
    "commit",
    "pushed",
    "pull_request",
    "stopping",
    "stopped",
    "cancelled",
    "failed",
    "interrupted",
)
ACTIVITY_KINDS = (
    "reasoning",
    *TOOL_EVENT_STATES,
    "tool_progress",
    "tool_reply",
    "tool_rejected",
)
ACTIVITY_UPDATE_KINDS = (
    "tool_progress",
    *(kind for kind in TOOL_EVENT_STATES if kind != "tool_call"),
)


def next_activity_id(
    latest: int | None, *, boundary_after_start: bool
) -> int:
    if latest is None:
        return 1
    return latest + 1 if boundary_after_start else latest

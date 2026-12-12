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
    "inference_started",
    "inference_finished",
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


def assign_activity_id(
    kind: str,
    *,
    call_activity_id: int | None = None,
    inference_activity_id: int | None = None,
    latest_activity_id: int | None = None,
    boundary_after_start: bool = False,
) -> int | None:
    if kind not in ACTIVITY_KINDS:
        return None
    if kind == "inference_finished":
        return inference_activity_id
    if kind in ACTIVITY_UPDATE_KINDS and call_activity_id is not None:
        return call_activity_id
    if latest_activity_id is None:
        return 1
    if kind == "inference_started" or boundary_after_start:
        return latest_activity_id + 1
    return latest_activity_id

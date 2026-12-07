from ...application.history import TOOL_EVENT_STATES


def _kinds(*kinds: str) -> str:
    return "(" + ", ".join(f"'{kind}'" for kind in kinds) + ")"


# Boundaries refer to durable event IDs, not to the visible position of a row.
# Accepting a follow-up must not close the current activity.
ACTIVITY_BOUNDARY_KINDS = _kinds(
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
_TOOL_KINDS = (*TOOL_EVENT_STATES, "tool_progress", "tool_reply", "tool_rejected")
TOOL_EVENTS = f"e.kind IN {_kinds(*_TOOL_KINDS)}"
_ACTIVITY_KINDS = _kinds("reasoning", *_TOOL_KINDS)
_UPDATE_KINDS = _kinds(
    "tool_progress", *(kind for kind in TOOL_EVENT_STATES if kind != "tool_call")
)

# A tool update belongs to the group of its original call. The boundary and
# tool-call indexes avoid replaying the run for every page.
ACTIVITY_AFTER_EVENT_ID = f"""CASE
    WHEN e.kind IN {ACTIVITY_BOUNDARY_KINDS} THEN e.id
    WHEN e.kind IN {_ACTIVITY_KINDS} THEN coalesce((
        SELECT boundary.id FROM run_events boundary
        WHERE boundary.run_id = e.run_id
          AND boundary.kind IN {ACTIVITY_BOUNDARY_KINDS}
          AND boundary.id < coalesce(
              CASE WHEN e.kind IN {_UPDATE_KINDS} AND e.tool_call_id IS NOT NULL THEN (
                  SELECT call.id FROM run_events call
                  WHERE call.run_id = e.run_id AND call.kind = 'tool_call'
                    AND call.tool_call_id = e.tool_call_id AND call.text = e.text
                    AND call.id < e.id
                  ORDER BY call.id DESC LIMIT 1
              ) END, e.id)
        ORDER BY boundary.id DESC LIMIT 1
    ), 0)
END"""

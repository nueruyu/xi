# Event spellings are part of the stored timeline format.
_TOOL_EVENT_KINDS = (
    "tool_call",
    "tool_started",
    "tool_result",
    "tool_error",
    "tool_cancelled",
    "tool_interrupted",
)


def _kinds(*kinds: str) -> str:
    return "(" + ", ".join(f"'{kind}'" for kind in kinds) + ")"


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
_TOOL_KINDS = (*_TOOL_EVENT_KINDS, "tool_progress", "tool_reply", "tool_rejected")
TOOL_EVENTS = f"e.kind IN {_kinds(*_TOOL_KINDS)}"
ACTIVITY_KINDS = _kinds("reasoning", *_TOOL_KINDS)
_UPDATE_KINDS = _kinds(
    "tool_progress", *(kind for kind in _TOOL_EVENT_KINDS if kind != "tool_call")
)

FIRST_ACTIVITY_ID = 1
ACTIVITY_ID_TRIGGER_NAME = "run_event_activity_assigned"


def assign_activity_id_sql(event_id: str) -> str:
    # Reuse the original call's group for late updates. For new activity,
    # advance the latest group only if a visible boundary follows its start.
    return f"""UPDATE run_events SET activity_id = coalesce(
        CASE WHEN run_events.kind IN {_UPDATE_KINDS} THEN (
            SELECT call.activity_id FROM run_events call
            WHERE call.run_id = run_events.run_id AND call.kind = 'tool_call'
              AND call.tool_call_id = run_events.tool_call_id AND call.text = run_events.text
              AND call.id < run_events.id
            ORDER BY call.id DESC LIMIT 1
        ) END,
        (SELECT CASE WHEN EXISTS (
            SELECT 1 FROM run_events boundary
            WHERE boundary.run_id = run_events.run_id
              AND boundary.kind IN {ACTIVITY_BOUNDARY_KINDS}
              AND boundary.id > latest.id AND boundary.id < run_events.id
        ) THEN latest.activity_id + 1 ELSE latest.activity_id END
        FROM run_events latest
        WHERE latest.run_id = run_events.run_id AND latest.activity_id IS NOT NULL
          AND latest.id < run_events.id
        ORDER BY latest.activity_id DESC, latest.id LIMIT 1),
        {FIRST_ACTIVITY_ID}
    ) WHERE id = {event_id}"""


ACTIVITY_ID_TRIGGER = f"""CREATE TRIGGER {ACTIVITY_ID_TRIGGER_NAME}
AFTER INSERT ON run_events
WHEN NEW.kind IN {ACTIVITY_KINDS} AND NEW.activity_id IS NULL
BEGIN
    {assign_activity_id_sql("NEW.id")};
END"""

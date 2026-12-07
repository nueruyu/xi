import json
from collections.abc import Collection
from dataclasses import dataclass

from aiosqlite import Connection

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
ACTIVITY_KINDS = _kinds("reasoning", *_TOOL_KINDS)
_UPDATE_KINDS = _kinds(
    "tool_progress", *(kind for kind in TOOL_EVENT_STATES if kind != "tool_call")
)

# An update is assigned to its original call even after another message.
_ORIGINAL_CALL = f"""CASE WHEN e.kind IN {_UPDATE_KINDS} AND e.tool_call_id IS NOT NULL THEN (
    SELECT call.id FROM run_events call
    WHERE call.run_id = e.run_id AND call.kind = 'tool_call'
      AND call.tool_call_id = e.tool_call_id AND call.text = e.text
      AND call.id < e.id
    ORDER BY call.id DESC LIMIT 1
) END"""

# The boundary is an internal lookup key, not the public Activity identity.
ACTIVITY_BOUNDARY = f"""CASE WHEN e.kind IN {ACTIVITY_KINDS} THEN coalesce((
    SELECT boundary.id FROM run_events boundary
    WHERE boundary.run_id = e.run_id
      AND boundary.kind IN {ACTIVITY_BOUNDARY_KINDS}
      AND boundary.id < coalesce({_ORIGINAL_CALL}, e.id)
    ORDER BY boundary.id DESC LIMIT 1
), 0) END"""

# Seek the first activity in each interval using the event indexes. Empty
# intervals and late updates to earlier activities do not consume a number.
_MAX_EVENT_ID = 2**63 - 1
_POSITIONS = f"""WITH boundaries(run_id, boundary) AS (
    SELECT value, 0 FROM json_each(:ids)
    UNION ALL
    SELECT run_id, id FROM run_events
    WHERE run_id IN (SELECT value FROM json_each(:ids))
      AND kind IN {ACTIVITY_BOUNDARY_KINDS}
), intervals AS (
    SELECT run_id, boundary,
           lead(boundary, 1, {_MAX_EVENT_ID}) OVER (
               PARTITION BY run_id ORDER BY boundary
           ) AS end_id
    FROM boundaries
), starts AS MATERIALIZED (
    SELECT i.run_id, i.boundary, (
        SELECT e.id FROM run_events e
        WHERE e.run_id = i.run_id AND e.id > i.boundary AND e.id < i.end_id
          AND e.kind IN {ACTIVITY_KINDS}
          AND ({_ORIGINAL_CALL}) IS NULL
        ORDER BY e.id LIMIT 1
    ) AS first_event_id
    FROM intervals i
)
SELECT run_id, boundary, first_event_id,
       row_number() OVER (PARTITION BY run_id ORDER BY first_event_id) AS activity_id
FROM starts WHERE first_event_id IS NOT NULL"""


@dataclass(frozen=True, slots=True)
class ActivityPosition:
    id: int
    first_event_id: int


async def read_activity_positions(
    connection: Connection, run_ids: Collection[str]
) -> dict[tuple[str, int], ActivityPosition]:
    if not run_ids:
        return {}
    rows = await connection.execute_fetchall(
        _POSITIONS, {"ids": json.dumps(list(run_ids))}
    )
    return {
        (str(row["run_id"]), int(row["boundary"])): ActivityPosition(
            int(row["activity_id"]), int(row["first_event_id"])
        )
        for row in rows
    }

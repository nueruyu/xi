"""Separate model request identity from Activity grouping."""

from alembic import op
from sqlalchemy import Column, Integer, Text, case, column, select, table, text
from sqlalchemy.engine import Connection

revision = "0010_model_requests"
down_revision = "0009_tool_executions"
branch_labels = None
depends_on = None

_BOUNDARIES = {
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
}
_TOOL_UPDATES = {
    "tool_started",
    "tool_progress",
    "tool_result",
    "tool_error",
    "tool_cancelled",
    "tool_interrupted",
}
_ACTIVITIES = _TOOL_UPDATES | {
    "tool_call",
    "tool_reply",
    "tool_rejected",
    "reasoning",
    "inference_started",
    "inference_finished",
}
_events = table(
    "run_events",
    column("id", Integer),
    column("run_id", Text),
    column("kind", Text),
    column("text", Text),
    column("tool_call_id", Text),
    column("activity_id", Integer),
    column("model_request_id", Integer),
)


def _restore_run(connection: Connection, run_id: str) -> None:
    # Development versions used a new Activity for each inference. Restore
    # message boundaries and keep the original event IDs as request identity.
    result = connection.execute(
        select(
            _events.c.id,
            _events.c.kind,
            _events.c.tool_call_id,
            case(
                (_events.c.kind.in_(_TOOL_UPDATES | {"tool_call"}), _events.c.text),
                else_="",
            ).label("tool_name"),
        )
        .where(_events.c.run_id == run_id)
        .order_by(_events.c.id)
    )
    rows = result.mappings().all()
    latest_activity = 0
    boundary = False
    request_id: int | None = None
    request_activity: int | None = None
    calls: dict[tuple[str, str], tuple[int, int | None]] = {}
    for row in rows:
        kind = row["kind"]
        event_id = int(row["id"])
        if kind not in _ACTIVITIES and kind != "text":
            boundary |= kind in _BOUNDARIES
            continue
        call = (row["tool_call_id"], row["tool_name"])
        if kind in _TOOL_UPDATES and call in calls:
            activity_id, related_request = calls[call]
        elif kind == "inference_finished":
            activity_id, related_request = request_activity, request_id
        elif kind == "text":
            activity_id, related_request = None, request_id
        else:
            if latest_activity == 0 or boundary:
                latest_activity += 1
                boundary = False
            activity_id = latest_activity
            if kind == "inference_started":
                request_id = event_id
                request_activity = activity_id
            related_request = request_id
            if kind == "tool_call" and call[0] is not None:
                calls[call] = (activity_id, related_request)
        connection.execute(
            _events.update()
            .where(_events.c.id == event_id)
            .values(activity_id=activity_id, model_request_id=related_request)
        )
        boundary |= kind in _BOUNDARIES


def upgrade() -> None:
    op.add_column("run_events", Column("model_request_id", Integer))
    connection = op.get_bind()
    run_ids = connection.scalars(
        select(_events.c.run_id).where(_events.c.kind == "inference_started").distinct()
    ).all()
    for run_id in run_ids:
        _restore_run(connection, run_id)
    op.create_index(
        "run_events_by_model_request",
        "run_events",
        ["model_request_id", "id"],
        sqlite_where=text("model_request_id IS NOT NULL"),
    )


def downgrade() -> None:
    raise NotImplementedError("Model request identity is forward-only.")

from alembic.operations import Operations
from sqlalchemy import Column, Text, column, func, select, table
from sqlalchemy.engine import Connection

from ._columns import column_names


def migrate_session_activity(connection: Connection, ops: Operations) -> None:
    if "updated_at" not in column_names(connection, "sessions"):
        ops.add_column("sessions", Column("updated_at", Text))

    sessions = table(
        "sessions", column("id"), column("created_at"), column("updated_at")
    )
    runs = table("runs", column("id"), column("session_id"), column("created_at"))
    events = table("run_events", column("run_id"), column("observed_at"))
    last_run = select(func.max(func.julianday(runs.c.created_at))).where(
        runs.c.session_id == sessions.c.id
    )
    last_event = (
        select(func.max(func.julianday(events.c.observed_at)))
        .join_from(events, runs, runs.c.id == events.c.run_id)
        .where(runs.c.session_id == sessions.c.id)
    )
    last_activity = func.max(
        func.julianday(sessions.c.created_at),
        func.coalesce(last_run.scalar_subquery(), 0),
        func.coalesce(last_event.scalar_subquery(), 0),
    )
    connection.execute(
        sessions.update()
        .where(sessions.c.updated_at.is_(None))
        .values(updated_at=func.strftime("%Y-%m-%dT%H:%M:%fZ", last_activity))
    )

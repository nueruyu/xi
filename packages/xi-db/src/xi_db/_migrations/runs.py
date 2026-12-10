from alembic.operations import Operations
from sqlalchemy import Column, Integer, Text, column, select, table
from sqlalchemy.engine import Connection

from .._schema import create_instructions, create_runs
from ._columns import column_names

_runs = table(
    "runs",
    column("id", Text),
    column("session_id", Text),
    column("prompt", Text),
    column("status", Text),
    column("created_at", Text),
    column("rowid", Integer),
    column("outcome_text", Text),
)
_sessions = table("sessions", column("id", Text), column("active_run_id", Text))
_events = table(
    "run_events",
    column("id", Integer),
    column("run_id", Text),
    column("kind", Text),
    column("text", Text),
)


def migrate_run_instructions(connection: Connection, ops: Operations) -> bool:
    if "prompt" not in column_names(connection, "runs"):
        return False
    # Preserve the order of the previous runs and their event cursors. Only the
    # source for the initial instructions moves to its own table.
    connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    try:
        create_instructions(ops)
        instructions = table(
            "instructions",
            column("id"),
            column("session_id"),
            column("prompt"),
            column("created_at"),
        )
        connection.execute(
            instructions.insert().from_select(
                ("id", "session_id", "prompt", "created_at"),
                select(
                    _runs.c.id, _runs.c.session_id, _runs.c.prompt, _runs.c.created_at
                ),
            )
        )
        create_runs(ops, "upgraded_runs")
        upgraded = table(
            "upgraded_runs",
            column("id"),
            column("session_id"),
            column("initial_instruction_id"),
            column("status"),
            column("created_at"),
        )
        connection.execute(
            upgraded.insert().from_select(
                ("id", "session_id", "initial_instruction_id", "status", "created_at"),
                select(
                    _runs.c.id,
                    _runs.c.session_id,
                    _runs.c.id,
                    _runs.c.status,
                    _runs.c.created_at,
                ).order_by(_runs.c.rowid),
            )
        )
        ops.drop_table("runs")
        ops.rename_table("upgraded_runs", "runs")
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.exec_driver_sql("PRAGMA foreign_keys = ON")
    return True


def _restore_outcomes(connection: Connection) -> None:
    outcome = (
        select(_events.c.text)
        .where(_events.c.run_id == _runs.c.id, _events.c.kind == _runs.c.status)
        .order_by(_events.c.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    connection.execute(
        _runs.update()
        .where(
            _runs.c.status.in_(("completed", "failed", "interrupted")),
            _runs.c.outcome_text.is_(None),
        )
        .values(outcome_text=outcome)
    )


def migrate_run_history(
    connection: Connection, ops: Operations, *, moved_instructions: bool
) -> None:
    if "publication" in column_names(connection, "instructions"):
        ops.drop_column("instructions", "publication")
    if "outcome_text" not in column_names(connection, "runs"):
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        ops.add_column("runs", Column("outcome_text", Text))
        _restore_outcomes(connection)
        connection.commit()
    elif moved_instructions:
        _restore_outcomes(connection)
    if "active_run_id" not in column_names(connection, "sessions"):
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        # SQLite accepts an inline, nullable reference without rebuilding
        # sessions. Alembic's supported minimum cannot emit this clause.
        connection.exec_driver_sql(
            "ALTER TABLE sessions ADD COLUMN active_run_id TEXT REFERENCES runs(id)"
        )
        active_run = select(_runs.c.id).where(
            _runs.c.session_id == _sessions.c.id,
            _runs.c.status.in_(("running", "stopping")),
        )
        connection.execute(
            _sessions.update().values(active_run_id=active_run.scalar_subquery())
        )
        connection.commit()

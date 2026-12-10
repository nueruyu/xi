"""Store rolling session summaries and nullable saved names."""

from typing import cast

from alembic import op
from sqlalchemy import (
    Column,
    ForeignKey,
    Integer,
    Text,
    column,
    inspect,
    select,
    table,
)
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.engine import Inspector

revision = "0002_session_summaries"
down_revision = "0001_xi_sqlite"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("DROP TRIGGER IF EXISTS session_metadata_updated")
    columns = cast(Inspector, inspect(connection)).get_columns("sessions")
    if any(item["name"] == "title" and not item["nullable"] for item in columns):
        # Preserve all existing names, including the former default.
        connection.exec_driver_sql(
            "ALTER TABLE sessions RENAME COLUMN title TO legacy_title"
        )
        op.add_column("sessions", Column("title", Text))
        sessions = table(
            "sessions", column("title", Text), column("legacy_title", Text)
        )
        connection.execute(sessions.update().values(title=sessions.c.legacy_title))
        op.drop_column("sessions", "legacy_title")

    connection.exec_driver_sql(
        """CREATE TRIGGER session_metadata_updated
        AFTER UPDATE OF title, session_policy ON sessions
        WHEN NEW.title IS NOT OLD.title OR NEW.session_policy != OLD.session_policy
        BEGIN
            UPDATE sessions SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE id = NEW.id;
        END;"""
    )
    inputs = op.create_table(
        "session_summary_inputs",
        Column("id", Integer, primary_key=True, nullable=True),
        Column(
            "session_id",
            Text,
            ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        Column(
            "run_id",
            Text,
            ForeignKey("runs.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        if_not_exists=True,
    )
    op.create_index(
        "session_summary_inputs_by_session",
        "session_summary_inputs",
        ["session_id", "id"],
        if_not_exists=True,
    )
    op.create_table(
        "session_summaries",
        Column(
            "session_id",
            Text,
            ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=True,
        ),
        Column(
            "through_input_id",
            Integer,
            ForeignKey("session_summary_inputs.id", ondelete="CASCADE"),
        ),
        Column("title", Text, nullable=False),
        Column("content", Text, nullable=False),
        if_not_exists=True,
    )
    runs = table(
        "runs",
        column("id", Text),
        column("session_id", Text),
        column("summary_title", Text),
        column("summary", Text),
        column("rowid", Integer),
    )
    connection.execute(
        insert(inputs)
        .from_select(
            ["session_id", "run_id"],
            select(runs.c.session_id, runs.c.id)
            .where(runs.c.summary_title.is_not(None), runs.c.summary.is_not(None))
            .order_by(runs.c.rowid),
        )
        .on_conflict_do_nothing()
    )
    connection.exec_driver_sql(
        """CREATE TRIGGER IF NOT EXISTS session_summary_input_created
        AFTER UPDATE OF summary ON runs
        WHEN OLD.summary IS NULL AND NEW.summary IS NOT NULL AND NEW.summary_title IS NOT NULL
        BEGIN
            INSERT INTO session_summary_inputs (session_id, run_id) VALUES (NEW.session_id, NEW.id);
        END;"""
    )


def downgrade() -> None:
    raise NotImplementedError("Session summary migration is forward-only.")

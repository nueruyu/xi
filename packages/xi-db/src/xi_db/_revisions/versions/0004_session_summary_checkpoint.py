"""Track rolling session summaries by Run execution order."""

from alembic import op

revision = "0004_session_summary_checkpoint"
down_revision = "0003_nullable_summary_title"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    columns = connection.exec_driver_sql(
        "PRAGMA table_info(session_summaries)"
    ).mappings()
    if any(column["name"] == "last_run_id" for column in columns):
        connection.exec_driver_sql(
            "DROP TRIGGER IF EXISTS session_summary_input_created"
        )
        connection.exec_driver_sql("DROP TABLE IF EXISTS session_summary_inputs")
        return
    connection.exec_driver_sql(
        """CREATE TABLE session_summaries_next (
            session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
            last_run_id TEXT REFERENCES runs(id) ON DELETE SET NULL,
            title TEXT,
            content TEXT NOT NULL
        )"""
    )
    connection.exec_driver_sql(
        """INSERT INTO session_summaries_next (session_id, last_run_id, title, content)
        SELECT summary.session_id, (
            SELECT runs.id FROM session_summary_inputs incoming
            JOIN runs ON runs.id = incoming.run_id
            WHERE incoming.session_id = summary.session_id
              AND incoming.id <= summary.through_input_id
            ORDER BY runs.rowid DESC LIMIT 1
        ), summary.title, summary.content
        FROM session_summaries summary"""
    )
    connection.exec_driver_sql("DROP TABLE session_summaries")
    connection.exec_driver_sql(
        "ALTER TABLE session_summaries_next RENAME TO session_summaries"
    )
    connection.exec_driver_sql("DROP TRIGGER session_summary_input_created")
    connection.exec_driver_sql("DROP TABLE session_summary_inputs")


def downgrade() -> None:
    raise NotImplementedError("The session summary checkpoint is forward-only.")

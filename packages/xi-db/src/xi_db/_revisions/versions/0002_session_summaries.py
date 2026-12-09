"""Store rolling session summaries and nullable saved names."""

from alembic import op

revision = "0002_session_summaries"
down_revision = "0001_xi_sqlite"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("DROP TRIGGER IF EXISTS session_metadata_updated")
    columns = connection.exec_driver_sql("PRAGMA table_info(sessions)").mappings()
    if any(column["name"] == "title" and column["notnull"] for column in columns):
        # Preserve all existing names, including the former default.
        connection.exec_driver_sql(
            "ALTER TABLE sessions RENAME COLUMN title TO legacy_title"
        )
        connection.exec_driver_sql("ALTER TABLE sessions ADD COLUMN title TEXT")
        connection.exec_driver_sql("UPDATE sessions SET title = legacy_title")
        connection.exec_driver_sql("ALTER TABLE sessions DROP COLUMN legacy_title")

    connection.exec_driver_sql(
        """CREATE TRIGGER session_metadata_updated
        AFTER UPDATE OF title, session_policy ON sessions
        WHEN NEW.title IS NOT OLD.title OR NEW.session_policy != OLD.session_policy
        BEGIN
            UPDATE sessions SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE id = NEW.id;
        END;"""
    )
    connection.exec_driver_sql(
        """CREATE TABLE IF NOT EXISTS session_summary_inputs (
            id INTEGER PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
            run_id TEXT NOT NULL UNIQUE REFERENCES runs(id) ON DELETE CASCADE
        )"""
    )
    connection.exec_driver_sql(
        """CREATE INDEX IF NOT EXISTS session_summary_inputs_by_session
        ON session_summary_inputs(session_id, id)"""
    )
    connection.exec_driver_sql(
        """CREATE TABLE IF NOT EXISTS session_summaries (
            session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
            through_input_id INTEGER NOT NULL REFERENCES session_summary_inputs(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            content TEXT NOT NULL
        )"""
    )
    connection.exec_driver_sql(
        """INSERT OR IGNORE INTO session_summary_inputs (session_id, run_id)
        SELECT session_id, id FROM runs
        WHERE summary_title IS NOT NULL AND summary IS NOT NULL ORDER BY rowid"""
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

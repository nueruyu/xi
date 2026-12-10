"""Keep usage refresh events out of session recency."""

from alembic import op

revision = "0005_ignore_usage_for_recency"
down_revision = "0004_session_summary_checkpoint"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("DROP TRIGGER session_activity_updated")
    connection.exec_driver_sql(
        """CREATE TRIGGER session_activity_updated AFTER INSERT ON run_events
        WHEN NEW.kind <> 'usage_updated'
        BEGIN
            UPDATE sessions SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE id = (SELECT session_id FROM runs WHERE id = NEW.run_id);
        END;"""
    )


def downgrade() -> None:
    raise NotImplementedError("The session recency migration is forward-only.")

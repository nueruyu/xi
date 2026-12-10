"""Move activity projection out of database triggers."""

from alembic import op

revision = "0006_remove_activity_triggers"
down_revision = "0005_ignore_usage_for_recency"
branch_labels = None
depends_on = None

_TRIGGERS = (
    "session_activity_updated",
    "session_metadata_updated",
    "activity_run_queued",
    "activity_run_transition",
    "activity_instruction_assigned",
    "activity_instruction_delivered",
    "activity_publication_recorded",
    "run_event_activity_assigned",
)


def upgrade() -> None:
    connection = op.get_bind()
    for name in _TRIGGERS:
        connection.exec_driver_sql(f"DROP TRIGGER IF EXISTS {name}")


def downgrade() -> None:
    raise NotImplementedError("The activity migration is forward-only.")

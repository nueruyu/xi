"""Persist text output identity and the Run's final output references."""

from alembic import op
from sqlalchemy import Column, Text

revision = "0005_text_output_identity"
down_revision = "0004_session_summary_checkpoint"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", Column("final_output_ids", Text))
    op.add_column("run_events", Column("output_id", Text))
    op.add_column("run_events", Column("final_output_ids", Text))
    op.execute("DROP TRIGGER activity_run_transition")
    op.execute("""
        CREATE TRIGGER activity_run_transition AFTER UPDATE OF status ON runs
        WHEN NEW.status != OLD.status
        BEGIN
            INSERT INTO run_events (run_id, kind, text, final_output_ids)
            VALUES (
                NEW.id,
                CASE NEW.status WHEN 'running' THEN 'started' ELSE NEW.status END,
                CASE NEW.status
                    WHEN 'running' THEN 'Run started.'
                    WHEN 'stopping' THEN 'Stop requested.'
                    WHEN 'stopped' THEN 'Run stopped. Workspace changes were kept.'
                    ELSE COALESCE(NEW.outcome_text, '')
                END,
                CASE WHEN NEW.status = 'completed' THEN NEW.final_output_ids END
            );
        END
        """)


def downgrade() -> None:
    raise NotImplementedError("Text output identity is forward-only.")

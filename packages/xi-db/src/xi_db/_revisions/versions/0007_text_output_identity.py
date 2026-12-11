"""Persist text output identity."""

from alembic import op
from sqlalchemy import Column, Text

revision = "0007_text_output_identity"
down_revision = "0006_remove_activity_triggers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("run_events", Column("output_id", Text))


def downgrade() -> None:
    raise NotImplementedError("Text output identity is forward-only.")

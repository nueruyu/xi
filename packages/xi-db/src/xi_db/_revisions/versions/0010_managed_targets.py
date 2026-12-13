"""Persist the repository targets managed by a session."""

from alembic import op
from sqlalchemy import Column, Text, text

revision = "0010_managed_targets"
down_revision = "0009_tool_executions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # null represents the initial workspace branches of an existing session.
    # An explicitly empty list must remain empty after reload.
    op.add_column(
        "sessions",
        Column("managed_targets", Text, nullable=False, server_default=text("'null'")),
    )


def downgrade() -> None:
    op.drop_column("sessions", "managed_targets")

"""Persist the model profile selected for each run."""

from alembic import op
from sqlalchemy import Column, Text

revision = "0008_run_model_profile"
down_revision = "0007_text_output_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "runs", Column("model_profile", Text, nullable=False, server_default="medium")
    )


def downgrade() -> None:
    raise NotImplementedError("Run model profiles are forward-only.")

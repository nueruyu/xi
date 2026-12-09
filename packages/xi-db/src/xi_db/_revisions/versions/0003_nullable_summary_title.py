"""Allow a session summary to exist before a title is generated."""

from alembic import op
from sqlalchemy import Text

revision = "0003_nullable_summary_title"
down_revision = "0002_session_summaries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("session_summaries") as batch:
        batch.alter_column("title", existing_type=Text(), nullable=True)


def downgrade() -> None:
    raise NotImplementedError("Session summary titles can now be absent.")

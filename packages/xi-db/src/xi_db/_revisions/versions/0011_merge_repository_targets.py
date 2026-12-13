"""Merge the independent model request and managed repository target revisions."""

revision = "0011_merge_repository_targets"
down_revision = ("0010_model_requests", "0010_managed_targets")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

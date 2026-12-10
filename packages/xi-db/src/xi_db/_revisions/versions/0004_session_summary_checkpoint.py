"""Track rolling session summaries by Run execution order."""

from typing import cast

from alembic import op
from sqlalchemy import (
    Column,
    ForeignKey,
    Integer,
    Text,
    column,
    inspect,
    select,
    table,
)
from sqlalchemy.engine import Inspector

revision = "0004_session_summary_checkpoint"
down_revision = "0003_nullable_summary_title"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    columns = cast(Inspector, inspect(connection)).get_columns("session_summaries")
    if any(item["name"] == "last_run_id" for item in columns):
        connection.exec_driver_sql(
            "DROP TRIGGER IF EXISTS session_summary_input_created"
        )
        op.drop_table("session_summary_inputs", if_exists=True)
        return
    replacement = op.create_table(
        "session_summaries_next",
        Column(
            "session_id",
            Text,
            ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=True,
        ),
        Column("last_run_id", Text, ForeignKey("runs.id", ondelete="SET NULL")),
        Column("title", Text),
        Column("content", Text, nullable=False),
    )
    summaries = table(
        "session_summaries",
        column("session_id", Text),
        column("through_input_id", Integer),
        column("title", Text),
        column("content", Text),
    )
    inputs = table(
        "session_summary_inputs",
        column("id", Integer),
        column("session_id", Text),
        column("run_id", Text),
    )
    runs = table("runs", column("id", Text), column("rowid", Integer))
    last_run = (
        select(runs.c.id)
        .select_from(inputs.join(runs, runs.c.id == inputs.c.run_id))
        .where(
            inputs.c.session_id == summaries.c.session_id,
            inputs.c.id <= summaries.c.through_input_id,
        )
        .order_by(runs.c.rowid.desc())
        .limit(1)
        .correlate(summaries)
        .scalar_subquery()
    )
    connection.execute(
        replacement.insert().from_select(
            ["session_id", "last_run_id", "title", "content"],
            select(
                summaries.c.session_id, last_run, summaries.c.title, summaries.c.content
            ),
        )
    )
    op.drop_table("session_summaries")
    op.rename_table("session_summaries_next", "session_summaries")
    connection.exec_driver_sql("DROP TRIGGER session_summary_input_created")
    op.drop_table("session_summary_inputs")


def downgrade() -> None:
    raise NotImplementedError("The session summary checkpoint is forward-only.")

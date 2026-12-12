"""Persist tool execution state independently of the run event log."""

from alembic import op
from sqlalchemy import Column, ForeignKey, Text, UniqueConstraint

revision = "0009_tool_executions"
down_revision = "0008_run_model_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tool_executions",
        Column("id", Text, primary_key=True, nullable=False),
        Column(
            "run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
        ),
        Column("call_id", Text, nullable=False),
        Column("name", Text, nullable=False),
        Column("arguments", Text),
        Column("state", Text, nullable=False),
        Column("result", Text),
        Column("summary", Text),
        UniqueConstraint("run_id", "call_id"),
    )
    op.create_index(
        "tool_executions_by_run_state", "tool_executions", ["run_id", "state"]
    )
    # Existing accepted calls already have durable execution IDs. Reconstruct
    # their last known state once, without changing the original events.
    op.get_bind().exec_driver_sql("""
        INSERT INTO tool_executions (id, run_id, call_id, name, arguments, state, result)
        SELECT launch.tool_execution_id, launch.run_id, launch.tool_call_id,
            launch.text, launch.detail,
            CASE terminal.kind
                WHEN 'tool_result' THEN 'completed'
                WHEN 'tool_error' THEN 'failed'
                WHEN 'tool_cancelled' THEN 'cancelled'
                WHEN 'tool_interrupted' THEN 'interrupted'
                ELSE CASE WHEN EXISTS (
                    SELECT 1 FROM run_events started
                    WHERE started.run_id = launch.run_id
                        AND started.tool_call_id = launch.tool_call_id
                        AND started.kind = 'tool_started'
                ) THEN 'running' ELSE 'queued' END
            END,
            terminal.detail
        FROM run_events launch
        LEFT JOIN run_events terminal ON terminal.id = (
            SELECT max(e.id) FROM run_events e
            WHERE e.run_id = launch.run_id AND e.tool_call_id = launch.tool_call_id
                AND e.kind IN ('tool_result', 'tool_error', 'tool_cancelled', 'tool_interrupted')
        )
        WHERE launch.tool_execution_id IS NOT NULL AND launch.kind = 'tool_call'
        ORDER BY launch.id
    """)


def downgrade() -> None:
    raise NotImplementedError("Tool execution persistence is forward-only.")

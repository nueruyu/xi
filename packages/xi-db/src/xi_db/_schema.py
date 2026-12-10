"""Frozen schema for revision 0001 and the unversioned upgrade path."""

from alembic.operations import Operations
from sqlalchemy import (
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Text,
    UniqueConstraint,
    text,
)

from ._legacy_activity_grouping import ACTIVITY_BOUNDARY_KINDS


def create_instructions(ops: Operations) -> None:
    ops.create_table(
        "instructions",
        Column("id", Text, primary_key=True, nullable=True),
        Column(
            "session_id",
            Text,
            ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        Column("prompt", Text, nullable=False),
        Column("created_at", Text, nullable=False),
        UniqueConstraint("id", "session_id"),
        if_not_exists=True,
    )


def create_runs(ops: Operations, name: str = "runs") -> None:
    ops.create_table(
        name,
        Column("id", Text, primary_key=True, nullable=True),
        Column(
            "session_id",
            Text,
            ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        Column("initial_instruction_id", Text, nullable=False),
        Column("status", Text, nullable=False),
        Column("created_at", Text, nullable=False),
        Column("outcome_text", Text),
        Column("summary_title", Text),
        Column("summary", Text),
        ForeignKeyConstraint(
            ("initial_instruction_id", "session_id"),
            ("instructions.id", "instructions.session_id"),
            ondelete="CASCADE",
        ),
        if_not_exists=name == "runs",
    )


def create_workbench(ops: Operations) -> None:
    ops.create_table(
        "environments",
        Column("id", Text, primary_key=True, nullable=True),
        Column("name", Text, nullable=False),
        Column("image", Text, nullable=False),
        Column("repositories", Text, nullable=False),
        Column("environment_policy", Text, nullable=False, server_default=""),
        if_not_exists=True,
    )
    ops.create_table(
        "sessions",
        Column("id", Text, primary_key=True, nullable=True),
        Column("environment_id", Text, ForeignKey("environments.id"), nullable=False),
        Column("name", Text, nullable=False),
        Column("image", Text, nullable=False),
        Column("repositories", Text, nullable=False),
        Column("title", Text, nullable=False),
        Column("created_at", Text, nullable=False),
        Column("deleting", Integer, nullable=False, server_default=text("0")),
        Column("active_run_id", Text, ForeignKey("runs.id")),
        Column("environment_policy", Text, nullable=False, server_default=""),
        Column("session_policy", Text, nullable=False, server_default=""),
        Column("default_https_hosts", Text, nullable=False, server_default="[]"),
        Column("updated_at", Text),
        if_not_exists=True,
    )
    create_instructions(ops)
    create_runs(ops)
    ops.create_index(
        "runs_by_session", "runs", ["session_id", "created_at"], if_not_exists=True
    )
    ops.create_index(
        "one_executing_run_per_session",
        "runs",
        ["session_id"],
        unique=True,
        sqlite_where=text("status IN ('running', 'stopping')"),
        if_not_exists=True,
    )
    ops.create_table(
        "run_follow_ups",
        Column(
            "instruction_id",
            Text,
            ForeignKey("instructions.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=True,
        ),
        Column(
            "run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
        ),
        Column("delivered", Integer, nullable=False, server_default=text("0")),
        if_not_exists=True,
    )
    ops.create_index(
        "run_follow_ups_pending",
        "run_follow_ups",
        ["run_id", "delivered"],
        if_not_exists=True,
    )
    ops.create_table(
        "instruction_submissions",
        Column(
            "session_id",
            Text,
            ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        Column("submission_id", Text, primary_key=True),
        Column(
            "run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
        ),
        Column(
            "instruction_id",
            Text,
            ForeignKey("instructions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        if_not_exists=True,
    )
    ops.create_table(
        "run_events",
        Column("id", Integer, primary_key=True, nullable=True),
        Column(
            "run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
        ),
        Column("kind", Text, nullable=False),
        Column("text", Text, nullable=False),
        Column("detail", Text),
        Column("repository", Text),
        Column("tool_call_id", Text),
        Column("tool_execution_id", Text),
        Column("observed_at", Text),
        Column("patch_lines", Integer),
        Column("activity_id", Integer),
        sqlite_autoincrement=True,
        if_not_exists=True,
    )
    ops.create_index(
        "run_events_by_run", "run_events", ["run_id", "id"], if_not_exists=True
    )
    ops.create_index(
        "completed_events_by_run",
        "run_events",
        ["run_id", "id"],
        sqlite_where=text("kind = 'completed'"),
        if_not_exists=True,
    )
    ops.create_table(
        "run_publications",
        Column("id", Integer, primary_key=True, nullable=True),
        Column(
            "run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
        ),
        Column("action", Text, nullable=False),
        Column("repository", Text, nullable=False),
        Column("branch", Text, nullable=False),
        Column("commit_sha", Text, nullable=False),
        Column("pull_request_url", Text),
        Column("title", Text),
        if_not_exists=True,
    )


def create_tool_indexes(ops: Operations) -> None:
    ops.create_index(
        "tool_events_by_call",
        "run_events",
        ["run_id", "tool_call_id", "kind"],
        sqlite_where=text("tool_call_id IS NOT NULL"),
        if_not_exists=True,
    )
    ops.create_index(
        "tool_launch_by_call",
        "run_events",
        ["run_id", "tool_call_id"],
        unique=True,
        sqlite_where=text("tool_execution_id IS NOT NULL"),
        if_not_exists=True,
    )
    ops.create_index(
        "tool_launch_by_execution",
        "run_events",
        ["tool_execution_id"],
        unique=True,
        sqlite_where=text("tool_execution_id IS NOT NULL"),
        if_not_exists=True,
    )


def create_activity_indexes(ops: Operations) -> None:
    ops.create_index(
        "activity_boundaries_by_run",
        "run_events",
        ["run_id", "id"],
        sqlite_where=text(f"kind IN {ACTIVITY_BOUNDARY_KINDS}"),
        if_not_exists=True,
    )
    ops.create_index(
        "activity_ids_by_run",
        "run_events",
        ["run_id", text("activity_id DESC"), "id"],
        sqlite_where=text("activity_id IS NOT NULL"),
        if_not_exists=True,
    )


def create_inference_usage(ops: Operations) -> None:
    ops.create_table(
        "inference_usage",
        Column(
            "run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True
        ),
        Column("purpose", Text, primary_key=True),
        Column("inference_id", Text, primary_key=True),
        Column("summary", Text, nullable=False),
        if_not_exists=True,
    )


def create_run_metrics(ops: Operations) -> None:
    ops.create_table(
        "run_metrics",
        Column(
            "run_id",
            Text,
            ForeignKey("runs.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=True,
        ),
        Column("metrics", Text, nullable=False),
        if_not_exists=True,
    )

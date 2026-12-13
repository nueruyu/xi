from sqlalchemy import (
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    text,
)

from ._legacy_activity_grouping import ACTIVITY_BOUNDARY_KINDS

metadata = MetaData()

environments = Table(
    "environments",
    metadata,
    Column("id", Text, primary_key=True, nullable=True),
    Column("name", Text, nullable=False),
    Column("image", Text, nullable=False),
    Column("repositories", Text, nullable=False),
    Column("environment_policy", Text, nullable=False, server_default=text("''")),
)

sessions = Table(
    "sessions",
    metadata,
    Column("id", Text, primary_key=True, nullable=True),
    Column("environment_id", Text, ForeignKey("environments.id"), nullable=False),
    Column("name", Text, nullable=False),
    Column("image", Text, nullable=False),
    Column("repositories", Text, nullable=False),
    Column("title", Text),
    Column("created_at", Text, nullable=False),
    Column("deleting", Integer, nullable=False, server_default=text("0")),
    Column("active_run_id", Text, ForeignKey("runs.id", use_alter=True)),
    Column("environment_policy", Text, nullable=False, server_default=text("''")),
    Column("session_policy", Text, nullable=False, server_default=text("''")),
    Column("managed_targets", Text, nullable=False, server_default=text("'null'")),
    Column("default_https_hosts", Text, nullable=False, server_default=text("'[]'")),
    Column("updated_at", Text),
)

instructions = Table(
    "instructions",
    metadata,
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
)

runs = Table(
    "runs",
    metadata,
    Column("id", Text, primary_key=True, nullable=True),
    Column(
        "session_id",
        Text,
        ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("initial_instruction_id", Text, nullable=False),
    Column("model_profile", Text, nullable=False, server_default="medium"),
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
)
Index("runs_by_session", runs.c.session_id, runs.c.created_at)
Index(
    "one_executing_run_per_session",
    runs.c.session_id,
    unique=True,
    sqlite_where=text("status IN ('running', 'stopping')"),
)

run_follow_ups = Table(
    "run_follow_ups",
    metadata,
    Column(
        "instruction_id",
        Text,
        ForeignKey("instructions.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=True,
    ),
    Column("run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
    Column("delivered", Integer, nullable=False, server_default=text("0")),
)
Index("run_follow_ups_pending", run_follow_ups.c.run_id, run_follow_ups.c.delivered)

instruction_submissions = Table(
    "instruction_submissions",
    metadata,
    Column(
        "session_id",
        Text,
        ForeignKey("sessions.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    ),
    Column("submission_id", Text, primary_key=True, nullable=False),
    Column("run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
    Column(
        "instruction_id",
        Text,
        ForeignKey("instructions.id", ondelete="CASCADE"),
        nullable=False,
    ),
)

run_events = Table(
    "run_events",
    metadata,
    Column("id", Integer, primary_key=True, nullable=True),
    Column("run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("text", Text, nullable=False),
    Column("detail", Text),
    Column("repository", Text),
    Column("tool_call_id", Text),
    Column("tool_execution_id", Text),
    Column("observed_at", Text),
    Column("patch_lines", Integer),
    Column("activity_id", Integer),
    Column("output_id", Text),
    Column("model_request_id", Integer),
    sqlite_autoincrement=True,
)
Index("run_events_by_run", run_events.c.run_id, run_events.c.id)
Index(
    "run_events_by_model_request",
    run_events.c.model_request_id,
    run_events.c.id,
    sqlite_where=text("model_request_id IS NOT NULL"),
)
Index(
    "completed_events_by_run",
    run_events.c.run_id,
    run_events.c.id,
    sqlite_where=text("kind = 'completed'"),
)
Index(
    "tool_events_by_call",
    run_events.c.run_id,
    run_events.c.tool_call_id,
    run_events.c.kind,
    sqlite_where=text("tool_call_id IS NOT NULL"),
)
Index(
    "tool_launch_by_call",
    run_events.c.run_id,
    run_events.c.tool_call_id,
    unique=True,
    sqlite_where=text("tool_execution_id IS NOT NULL"),
)
Index(
    "tool_launch_by_execution",
    run_events.c.tool_execution_id,
    unique=True,
    sqlite_where=text("tool_execution_id IS NOT NULL"),
)
Index(
    "activity_boundaries_by_run",
    run_events.c.run_id,
    run_events.c.id,
    sqlite_where=text(f"kind IN {ACTIVITY_BOUNDARY_KINDS}"),
)
Index(
    "activity_ids_by_run",
    run_events.c.run_id,
    run_events.c.activity_id.desc(),
    run_events.c.id,
    sqlite_where=text("activity_id IS NOT NULL"),
)

tool_executions = Table(
    "tool_executions",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
    Column("call_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("arguments", Text),
    Column("state", Text, nullable=False),
    Column("result", Text),
    Column("summary", Text),
    UniqueConstraint("run_id", "call_id"),
)
Index("tool_executions_by_run_state", tool_executions.c.run_id, tool_executions.c.state)

# Retain legacy publication records; new operations use ordinary tool history.
run_publications = Table(
    "run_publications",
    metadata,
    Column("id", Integer, primary_key=True, nullable=True),
    Column("run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
    Column("action", Text, nullable=False),
    Column("repository", Text, nullable=False),
    Column("branch", Text, nullable=False),
    Column("commit_sha", Text, nullable=False),
    Column("pull_request_url", Text),
    Column("title", Text),
)

inference_usage = Table(
    "inference_usage",
    metadata,
    Column("run_id", Text, ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True),
    Column("purpose", Text, primary_key=True),
    Column("inference_id", Text, primary_key=True),
    Column("summary", Text, nullable=False),
)

run_metrics = Table(
    "run_metrics",
    metadata,
    Column(
        "run_id",
        Text,
        ForeignKey("runs.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=True,
    ),
    Column("metrics", Text, nullable=False),
)

session_summaries = Table(
    "session_summaries",
    metadata,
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

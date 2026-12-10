import json
from datetime import UTC, datetime
from typing import assert_never

from pydantic import TypeAdapter

from ...application.history import tool_event_kind
from ...application.run import (
    AgentMetrics,
    AgentReasoning,
    AgentText,
    ApprovalRequested,
    DiffSummary,
    DiffUnavailable,
    ExecutionObservation,
    InferenceUsageRecord,
    LocalCommit,
    ModelToolResponse,
    ModelUsage,
    RunDiff,
    RunObservation,
    ToolCall,
    ToolFinished,
    ToolProgress,
    ToolStarted,
    WorkspaceDiff,
)
from ...domain.exceptions import ConflictError
from ...domain.tool_execution import ProcessOutput
from ._database import SqliteDatabase
from ._run_events import append_run_event, record_run_activity
from ._timeline_projection import patch_line_count

usage_json = TypeAdapter(ModelUsage)
metrics_json = TypeAdapter(AgentMetrics)
preview_json = TypeAdapter(ProcessOutput)


def _activity_columns(
    observed: ExecutionObservation,
) -> tuple[str, str, str | None, str | None]:
    match observed:
        case InferenceUsageRecord() | AgentMetrics():
            return "usage_updated", "", None, None
        case AgentText(text):
            return "text", text, None, None
        case AgentReasoning(text):
            return "reasoning", text, None, None
        case ToolFinished(_, name, outcome, detail):
            return tool_event_kind(outcome), name, detail, None
        case ToolCall(name, arguments):
            return tool_event_kind("queued"), name, arguments, None
        case ToolStarted(name):
            return tool_event_kind("running"), name, None, None
        case ToolProgress(name, _, preview):
            return (
                "tool_progress",
                name,
                preview_json.dump_json(preview, exclude_none=True).decode(),
                None,
            )
        case ApprovalRequested():
            return "approval_requested", "Approval requested.", None, None
        case ModelToolResponse(name, _, arguments, response, detail):
            kind = "tool_reply" if response == "success" else "tool_rejected"
            return (
                kind,
                name,
                json.dumps(
                    {"arguments": arguments, "response": detail}, ensure_ascii=False
                ),
                None,
            )
        case LocalCommit(repository, commit, message):
            return "commit", commit, message, repository
        case WorkspaceDiff(repository, patch):
            return "diff", patch, None, repository
        case RunDiff(repository, patch):
            return (
                "run_diff",
                patch or "",
                "workspace" if patch is None else None,
                repository,
            )
        case DiffSummary(repository, stat, run_only):
            return (
                ("run_diff_summary" if run_only else "diff_summary"),
                stat,
                None,
                repository,
            )
        case DiffUnavailable(repository, reason, True):
            return "run_diff_unavailable", reason, None, repository
        case DiffUnavailable(repository, reason):
            return "diff_unavailable", reason, None, repository
        case _:
            assert_never(observed)


async def record_observation(db: SqliteDatabase, observation: RunObservation) -> None:
    observed = observation.observed
    call_id = None
    if isinstance(
        observed,
        (ToolCall, ToolStarted, ToolFinished, ModelToolResponse, ToolProgress),
    ):
        call_id = observed.call_id
    lines = (
        patch_line_count(observed.patch)
        if isinstance(observed, (WorkspaceDiff, RunDiff)) and observed.patch is not None
        else None
    )
    async with db.write_connection() as connection:
        if isinstance(observed, (InferenceUsageRecord, AgentMetrics)):
            # Only the latest cursor is needed to refresh the cumulative snapshot.
            await connection.exec_driver_sql(
                "DELETE FROM run_events WHERE run_id = ? AND kind = 'usage_updated'",
                (observation.run_id.value,),
            )
            if isinstance(observed, InferenceUsageRecord):
                await connection.exec_driver_sql(
                    """INSERT INTO inference_usage (run_id, purpose, inference_id, summary)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(run_id, purpose, inference_id)
                       DO UPDATE SET summary=excluded.summary""",
                    (
                        observation.run_id.value,
                        observed.purpose,
                        observed.inference_id,
                        usage_json.dump_json(observed.usage).decode(),
                    ),
                )
            else:
                await connection.exec_driver_sql(
                    """INSERT INTO run_metrics (run_id, metrics) VALUES (?, ?)
                       ON CONFLICT(run_id) DO UPDATE SET metrics=excluded.metrics""",
                    (
                        observation.run_id.value,
                        metrics_json.dump_json(observed).decode(),
                    ),
                )
        if isinstance(observed, (ToolProgress, ToolFinished)):
            # Advancing IDs allow a reconnecting SSE client to observe replacements.
            await connection.exec_driver_sql(
                "DELETE FROM run_events WHERE run_id = ? AND kind = 'tool_progress' AND tool_call_id = ?",
                (observation.run_id.value, call_id),
            )
        launch = isinstance(observed, ToolCall)
        kind, text, detail, repository = _activity_columns(observed)
        inserted = await append_run_event(
            connection,
            observation.run_id,
            kind,
            text,
            detail,
            repository=repository,
            tool_call_id=call_id,
            tool_execution_id=observed.execution_id.value
            if isinstance(observed, ToolCall)
            else None,
            patch_lines=lines,
            observed_at=datetime.now(UTC).isoformat(),
            ignore_conflict=launch,
        )
        if launch and not inserted:
            raise ConflictError("This tool call or execution ID was already used.")
        if inserted and observation.records_session_activity:
            await record_run_activity(db, observation.run_id)

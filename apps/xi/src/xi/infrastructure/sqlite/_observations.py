import json
from datetime import UTC, datetime
from functools import partial
from typing import assert_never

from pydantic import TypeAdapter
from sqlalchemy.dialects.sqlite import insert
from xi_db import inference_usage, run_events, run_metrics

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
    RecordRunObservation,
    RunDiff,
    RunObservation,
    ToolCall,
    ToolFinished,
    ToolOutputSummary,
    ToolProgress,
    ToolStarted,
    WorkspaceDiff,
)
from ...domain.exceptions import ConflictError
from ...domain.tool_execution import ProcessOutput
from ._database import SqliteDatabase
from ._run_events import append_run_event
from ._timeline_projection import patch_line_count
from ._tool_execution_repository import SqliteToolExecutionRepository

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
        case ToolOutputSummary():
            return (
                "tool_output_summary",
                observed.name,
                json.dumps(
                    {
                        "execution_id": observed.execution_id.value,
                        "content": observed.content,
                        "original_bytes": observed.original_bytes,
                        "summary_bytes": observed.summary_bytes,
                        "metadata": observed.metadata,
                    },
                    ensure_ascii=False,
                ),
                None,
            )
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
    await RecordRunObservation(
        SqliteToolExecutionRepository(db), partial(_record_event, db)
    ).execute(observation)


async def _record_event(db: SqliteDatabase, observation: RunObservation) -> None:
    observed = observation.observed
    call_id = None
    if isinstance(
        observed,
        (
            ToolCall,
            ToolStarted,
            ToolFinished,
            ModelToolResponse,
            ToolProgress,
            ToolOutputSummary,
        ),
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
            await connection.execute(
                run_events.delete().where(
                    run_events.c.run_id == observation.run_id.value,
                    run_events.c.kind == "usage_updated",
                )
            )
            if isinstance(observed, InferenceUsageRecord):
                usage = insert(inference_usage).values(
                    run_id=observation.run_id.value,
                    purpose=observed.purpose,
                    inference_id=observed.inference_id,
                    summary=usage_json.dump_json(observed.usage).decode(),
                )
                await connection.execute(
                    usage.on_conflict_do_update(
                        index_elements=[
                            inference_usage.c.run_id,
                            inference_usage.c.purpose,
                            inference_usage.c.inference_id,
                        ],
                        set_={"summary": usage.excluded.summary},
                    )
                )
            else:
                metrics = insert(run_metrics).values(
                    run_id=observation.run_id.value,
                    metrics=metrics_json.dump_json(observed).decode(),
                )
                await connection.execute(
                    metrics.on_conflict_do_update(
                        index_elements=[run_metrics.c.run_id],
                        set_={"metrics": metrics.excluded.metrics},
                    )
                )
        if isinstance(observed, (ToolProgress, ToolFinished)):
            # Advancing IDs allow a reconnecting SSE client to observe replacements.
            await connection.execute(
                run_events.delete().where(
                    run_events.c.run_id == observation.run_id.value,
                    run_events.c.kind == "tool_progress",
                    run_events.c.tool_call_id == call_id,
                )
            )
        kind, text, detail, repository = _activity_columns(observed)
        launch = isinstance(observed, ToolCall)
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
            output_id=observed.output_id if isinstance(observed, AgentText) else None,
        )
        if launch and not inserted:
            raise ConflictError("This tool call or execution ID was already used.")

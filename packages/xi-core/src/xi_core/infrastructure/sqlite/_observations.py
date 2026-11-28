import json
from typing import assert_never

from ...application.run import (
    AgentText,
    DiffUnavailable,
    ExecutionObservation,
    LocalCommit,
    RunDiff,
    RunObservation,
    ShellProgress,
    ToolCall,
    ToolError,
    ToolOutput,
    WorkspaceDiff,
    WorkspacePreparation,
)
from ._database import SqliteDatabase


def _activity_columns(
    observed: ExecutionObservation,
) -> tuple[str, str, str | None, str | None]:
    match observed:
        case WorkspacePreparation(ready):
            text = (
                "Repositories are ready." if ready else "Opening the session workspace."
            )
            return "workspace", text, None, None
        case AgentText(text):
            return "text", text, None, None
        case ToolCall(name, arguments):
            return "tool_call", name, arguments, None
        case ToolOutput(name, output):
            return "tool_result", name, output, None
        case ShellProgress(_, stdout, stderr):
            return (
                "tool_progress",
                "shell",
                json.dumps({"stdout": stdout, "stderr": stderr}, ensure_ascii=False),
                None,
            )
        case ToolError(name, message):
            return "tool_error", name, message, None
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
        case DiffUnavailable(repository, reason, True):
            return "run_diff_unavailable", reason, None, repository
        case DiffUnavailable(repository, reason):
            return "diff_unavailable", reason, None, repository
        case _:
            assert_never(observed)


def patch_line_count(patch: str) -> int:
    return len(patch.splitlines())


async def record_observation(db: SqliteDatabase, observation: RunObservation) -> None:
    observed = observation.observed
    call_id = (
        observed.call_id
        if isinstance(observed, (ToolCall, ToolOutput, ToolError, ShellProgress))
        else None
    )
    lines = (
        patch_line_count(observed.patch)
        if isinstance(observed, (WorkspaceDiff, RunDiff)) and observed.patch is not None
        else None
    )
    async with db.write_connection() as connection:
        if isinstance(observed, (ShellProgress, ToolOutput)) and call_id:
            # Advancing IDs allow a reconnecting SSE client to observe replacements.
            await connection.execute(
                "DELETE FROM run_events WHERE run_id = ? AND kind = 'tool_progress' AND tool_call_id = ?",
                (observation.run_id.value, call_id),
            )
        await connection.execute(
            """INSERT INTO run_events (run_id, kind, text, detail, repository, tool_call_id, patch_lines, observed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))""",
            (observation.run_id.value, *_activity_columns(observed), call_id, lines),
        )

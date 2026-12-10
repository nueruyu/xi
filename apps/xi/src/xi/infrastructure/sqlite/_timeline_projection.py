import json
from typing import Literal

from sqlalchemy.engine import RowMapping as Row

from ...application.history import (
    TOOL_EVENT_STATES,
    SessionTimelineEntry,
    ToolHistorySummary,
)
from ...domain.run import RunId

TOOL_EVENT_KINDS = (*TOOL_EVENT_STATES, "tool_progress", "tool_reply", "tool_rejected")
TOOL_EVENTS = "e.kind IN (" + ", ".join(f"'{kind}'" for kind in TOOL_EVENT_KINDS) + ")"

RECENT_RUN_ROWID = "(SELECT rowid FROM runs WHERE id = :first_recent)"


# Leave malformed and legacy shell payloads inline so the existing renderer can
# interpret them. Only normal shell results can be reduced to a known exit code.
def _compact_events(defer_patch_inputs: bool) -> str:
    # Preserve the legacy parser for double-encoded argument objects.
    patch_input = (
        """WHEN kind = 'tool_call' AND text IN (SELECT key FROM json_each(:formats) WHERE value = 'patch') THEN
        CASE WHEN json_valid(detail) THEN json_type(detail) = 'object' ELSE 1 END"""
        if defer_patch_inputs
        else ""
    )
    return f"""(SELECT *, CASE
        WHEN detail IS NULL OR kind NOT IN ('tool_call', 'tool_result') OR length(CAST(detail AS BLOB)) <= 4096 THEN 0
        {patch_input}
        WHEN kind != 'tool_result' THEN 0
        WHEN text NOT IN (SELECT key FROM json_each(:formats) WHERE value = 'process') THEN 1
        WHEN json_valid(detail) THEN json_type(detail, '$.exit_code') IN ('integer', 'real')
            AND json_type(detail, '$.stdout') = 'text' AND json_type(detail, '$.stderr') = 'text'
        ELSE 0 END AS detail_deferred FROM run_events)"""


# Keep the compact SQLite projection together: it must detect legacy JSON and
# avoid materializing patch, tool and message bodies before pagination.
def timeline_sql(
    defer_patches: bool,
    compact: bool = False,
    defer_patch_inputs: bool = False,
    *,
    defer_message_bodies: Literal["older", "all"] | None = None,
) -> str:
    if not (defer_patches or compact):
        return "SELECT e.* FROM run_events e JOIN runs ON runs.id = e.run_id"
    source = _compact_events(defer_patch_inputs) if compact else "run_events"
    result_detail = (
        """WHEN e.detail_deferred THEN CASE
        WHEN e.kind = 'tool_call' AND json_valid(e.detail) THEN
        json_object('repository', json_extract(e.detail, '$.repository'))
        WHEN e.text IN (SELECT key FROM json_each(:formats) WHERE value = 'process') THEN
        json_object('exit_code', json_extract(e.detail, '$.exit_code')) END"""
        if compact
        else ""
    )
    flag = ", e.detail_deferred" if compact else ""
    text_projection = ""
    if defer_message_bodies is not None:
        deferred_text = (
            "e.kind IN ('completed','text') AND length(CAST(e.text AS BLOB)) > 1024"
        )
        if defer_message_bodies == "older":
            deferred_text += f" AND runs.rowid < {RECENT_RUN_ROWID}"
        text_projection = f"WHEN {deferred_text} THEN ''"
        flag += f", ({deferred_text}) AS text_deferred"
    return f"""SELECT e.id, e.run_id, e.kind, e.repository, e.tool_call_id, e.observed_at,
        CASE WHEN e.kind IN ('diff', 'run_diff') THEN '' {text_projection} ELSE e.text END AS text,
        CASE WHEN e.kind IN ('diff', 'run_diff') AND e.detail IS NULL THEN 'deferred'
             {result_detail} ELSE e.detail END AS detail{flag},
        e.activity_id, e.output_id, e.final_output_ids
        FROM {source} e JOIN runs ON runs.id = e.run_id"""


def patch_line_count(patch: str) -> int:
    return len(patch.splitlines())


def summarized_timeline_sql() -> str:
    # Count only queried legacy patches that lack stored line counts.
    patch = "e.kind IN ('diff', 'run_diff') AND e.detail IS NULL"
    return f"""SELECT e.id, e.run_id, e.kind, e.repository, e.tool_call_id, e.observed_at, e.detail,
        CASE WHEN {patch} THEN '' ELSE e.text END AS text,
        CASE WHEN {patch} THEN coalesce(e.patch_lines, xi_patch_lines(e.text)) END AS summary_lines,
        e.activity_id, e.output_id, e.final_output_ids
        FROM run_events e JOIN runs ON runs.id = e.run_id"""


# Only pre-identity histories use text equality. New completion events retain
# their cursor and reference the actual outputs without removing any text.
VISIBLE_MESSAGES = """(e.kind != 'text' OR e.output_id IS NOT NULL OR NOT EXISTS (
    SELECT 1 FROM run_events answer WHERE answer.run_id = e.run_id
    AND answer.kind = 'completed' AND answer.final_output_ids IS NULL
    AND answer.id > e.id AND answer.text = e.text
))"""


OLD_TOOLS = f"""{TOOL_EVENTS} AND runs.status = 'completed'
    AND runs.rowid < {RECENT_RUN_ROWID}"""

TOOL_HISTORY_COUNTS = """count(*) AS event_count,
    count(*) FILTER (WHERE e.kind IN ('tool_call', 'tool_reply', 'tool_rejected')) AS calls,
    count(*) FILTER (WHERE e.kind IN ('tool_error', 'tool_rejected')) AS failed,
    count(*) FILTER (WHERE e.kind = 'tool_cancelled') AS cancelled,
    count(*) FILTER (WHERE e.kind = 'tool_interrupted') AS interrupted"""


def tool_history_summary(row: Row) -> ToolHistorySummary:
    return ToolHistorySummary(
        run_id=RunId(row["run_id"]),
        through_event_id=row["cursor"],
        event_count=row["event_count"],
        calls=row["calls"],
        failed=row["failed"],
        cancelled=row["cancelled"],
        interrupted=row["interrupted"],
    )


def timeline_entry(row: Row) -> SessionTimelineEntry:
    return SessionTimelineEntry(
        row["id"],
        RunId(row["run_id"]),
        row["kind"],
        row["text"],
        row["detail"],
        row["repository"],
        row["tool_call_id"],
        row["observed_at"],
        "detail_deferred" in row.keys() and bool(row["detail_deferred"]),
        "text_deferred" in row.keys() and bool(row["text_deferred"]),
        row["summary_lines"] if "summary_lines" in row.keys() else None,
        row["activity_id"],
        row["output_id"],
        tuple(json.loads(row["final_output_ids"]))
        if row["final_output_ids"] is not None
        else None,
    )

from collections.abc import Iterable
from typing import Literal

from aiosqlite import Connection, Row

from ...application.history import SessionTimelineEntry, ToolHistorySummary
from ...domain.run import RunId
from ._activity_grouping import (
    ACTIVITY_BOUNDARY,
    TOOL_EVENTS,
    read_activity_positions,
)
from ._observations import patch_line_count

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


def timeline_sql(
    defer_patches: bool,
    compact: bool = False,
    defer_patch_inputs: bool = False,
    *,
    defer_message_bodies: Literal["older", "all"] | None = None,
) -> str:
    if not (defer_patches or compact):
        return (
            f"SELECT e.*, {ACTIVITY_BOUNDARY} AS activity_boundary "
            "FROM run_events e JOIN runs ON runs.id = e.run_id"
        )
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
        {ACTIVITY_BOUNDARY} AS activity_boundary
        FROM {source} e JOIN runs ON runs.id = e.run_id"""


async def summarized_timeline_sql(connection: Connection) -> str:
    # Count older patches individually on SQLite's worker thread, without a history backfill.
    await connection.create_function(  # pyright: ignore[reportUnknownMemberType]
        "xi_patch_lines", 1, patch_line_count, deterministic=True
    )
    patch = "e.kind IN ('diff', 'run_diff') AND e.detail IS NULL"
    return f"""SELECT e.id, e.run_id, e.kind, e.repository, e.tool_call_id, e.observed_at, e.detail,
        CASE WHEN {patch} THEN '' ELSE e.text END AS text,
        CASE WHEN {patch} THEN coalesce(e.patch_lines, xi_patch_lines(e.text)) END AS summary_lines,
        {ACTIVITY_BOUNDARY} AS activity_boundary
        FROM run_events e JOIN runs ON runs.id = e.run_id"""


# A completed answer can repeat text streamed earlier in the same run. Its
# later event ID stays in the compact timeline so consumers can resume there.
VISIBLE_MESSAGES = """(e.kind != 'text' OR NOT EXISTS (
    SELECT 1 FROM run_events answer WHERE answer.run_id = e.run_id
    AND answer.kind = 'completed' AND answer.id > e.id AND answer.text = e.text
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


def _timeline_entry(row: Row, activity_id: int | None) -> SessionTimelineEntry:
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
        activity_id,
    )


async def timeline_entries(
    connection: Connection, rows: Iterable[Row]
) -> tuple[SessionTimelineEntry, ...]:
    batch = tuple(rows)
    positions = await read_activity_positions(
        connection,
        {str(row["run_id"]) for row in batch if row["activity_boundary"] is not None},
    )
    entries: list[SessionTimelineEntry] = []
    for row in batch:
        position = positions.get((str(row["run_id"]), row["activity_boundary"]))
        entries.append(_timeline_entry(row, position.id if position else None))
    return tuple(entries)

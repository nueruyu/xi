from aiosqlite import Connection, Row

from ...application.history import SessionTimelineEntry
from ...domain.run import RunId
from ._observations import patch_line_count


# Leave malformed and legacy shell payloads inline so the existing renderer can
# interpret them. Keep the exit code or continuation ID when deferring shell output.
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
        WHEN json_valid(detail) THEN (json_type(detail, '$.exit_code') IN ('integer', 'real') OR json_type(detail, '$.session_id') = 'text')
            AND json_type(detail, '$.stdout') = 'text' AND json_type(detail, '$.stderr') = 'text'
        ELSE 0 END AS detail_deferred FROM run_events)"""


def timeline_sql(
    defer_patches: bool,
    compact: bool = False,
    defer_patch_inputs: bool = False,
    *,
    windowed: bool = False,
) -> str:
    if not (defer_patches or compact):
        return "SELECT e.* FROM run_events e JOIN runs ON runs.id = e.run_id"
    source = _compact_events(defer_patch_inputs) if compact else "run_events"
    result_detail = (
        """WHEN e.detail_deferred THEN CASE
        WHEN e.kind = 'tool_call' AND json_valid(e.detail) THEN
        json_object('repository', json_extract(e.detail, '$.repository'))
        WHEN e.text IN (SELECT key FROM json_each(:formats) WHERE value = 'process') THEN
        CASE WHEN json_type(e.detail, '$.exit_code') IN ('integer', 'real')
             THEN json_object('exit_code', json_extract(e.detail, '$.exit_code'))
             ELSE json_object('session_id', json_extract(e.detail, '$.session_id')) END END"""
        if compact
        else ""
    )
    flag = ", e.detail_deferred" if compact else ""
    text_projection = ""
    if windowed:
        # The subquery uses the same run insertion order as the transcript.
        old_text = """e.kind IN ('completed','text') AND length(CAST(e.text AS BLOB)) > 1024
            AND runs.rowid < (SELECT rowid FROM runs WHERE id = :first_recent)"""
        text_projection = f"WHEN {old_text} THEN ''"
        flag += f", ({old_text}) AS text_deferred"
    return f"""SELECT e.id, e.run_id, e.kind, e.repository, e.tool_call_id, e.observed_at,
        CASE WHEN e.kind IN ('diff', 'run_diff') THEN '' {text_projection} ELSE e.text END AS text,
        CASE WHEN e.kind IN ('diff', 'run_diff') AND e.detail IS NULL THEN 'deferred'
             {result_detail} ELSE e.detail END AS detail{flag}
        FROM {source} e JOIN runs ON runs.id = e.run_id"""


async def summarized_timeline_sql(connection: Connection) -> str:
    # Count older patches individually on SQLite's worker thread, without a history backfill.
    await connection.create_function(  # pyright: ignore[reportUnknownMemberType]
        "xi_patch_lines", 1, patch_line_count, deterministic=True
    )
    patch = "e.kind IN ('diff', 'run_diff') AND e.detail IS NULL"
    return f"""SELECT e.id, e.run_id, e.kind, e.repository, e.tool_call_id, e.observed_at, e.detail,
        CASE WHEN {patch} THEN '' ELSE e.text END AS text,
        CASE WHEN {patch} THEN coalesce(e.patch_lines, xi_patch_lines(e.text)) END AS summary_lines
        FROM run_events e JOIN runs ON runs.id = e.run_id"""


# A completed answer can repeat text streamed earlier in the same run. Its
# later event ID stays in the compact timeline so consumers can resume there.
VISIBLE_MESSAGES = """ AND (e.kind != 'text' OR NOT EXISTS (
    SELECT 1 FROM run_events answer WHERE answer.run_id = e.run_id
    AND answer.kind = 'completed' AND answer.id > e.id AND answer.text = e.text
))"""


TOOL_EVENTS = "e.kind IN ('tool_call', 'tool_result', 'tool_error', 'tool_progress')"
OLD_TOOLS = f"""{TOOL_EVENTS} AND runs.status = 'completed'
    AND runs.rowid < (SELECT rowid FROM runs WHERE id = :first_recent)"""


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
    )

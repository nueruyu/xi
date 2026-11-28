import json
import re
from collections.abc import Mapping
from heapq import merge
from html import unescape
from operator import attrgetter
from typing import Literal, cast

from aiosqlite import Connection, Row

from ...application.run import InstructionDeliveryView, RunView
from ...application.session import (
    SessionDetail,
    SessionListItem,
    SessionQueryService,
    SessionTimelineEntry,
    SessionView,
)
from ...domain.environment import EnvironmentId
from ...domain.run import InstructionId, RunId, RunStatus
from ...domain.session import SessionId
from ._database import SqliteDatabase
from ._observations import patch_line_count
from ._rows import repository_names

_session_columns = "SELECT id, environment_id, name, repositories, title, created_at, deleting FROM sessions"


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


def _timeline(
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
        json_object('exit_code', json_extract(e.detail, '$.exit_code')) END"""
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


async def _summarized_timeline(connection: Connection) -> str:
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
_visible_messages = """ AND (e.kind != 'text' OR NOT EXISTS (
    SELECT 1 FROM run_events answer WHERE answer.run_id = e.run_id
    AND answer.kind = 'completed' AND answer.id > e.id AND answer.text = e.text
))"""


_tool_events = "e.kind IN ('tool_call', 'tool_result', 'tool_error', 'tool_progress')"
_old_tools = f"""{_tool_events} AND runs.status = 'completed'
    AND runs.rowid < (SELECT rowid FROM runs WHERE id = :first_recent)"""


def _message_sql(ids: list[int]) -> str:
    placeholders = ", ".join("?" for _ in ids)
    return f"""SELECT e.id, e.text FROM run_events e JOIN runs ON runs.id = e.run_id
               WHERE runs.session_id = ? AND e.id IN ({placeholders}) AND e.kind IN ('text', 'completed')"""


# CommonMark references require a semicolon and limit the length of numeric references.
_character_reference = re.compile(
    r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{0,31});"
)


def _search_characters(text: str, bucketed: bool) -> str | None:
    characters = {c for c in set(text.casefold()) if c.isalnum()}
    if "&" in text:
        for reference in set(_character_reference.findall(text)):
            # The worker can match either the Markdown source or its rendered text.
            characters.update(c for c in unescape(reference).casefold() if c.isalnum())
    if "!" in text:
        characters.update("image")  # Rendered fallback for an image without alt text.
    if len(characters) <= 256:
        return "".join(sorted(characters))
    if not bucketed:
        return None
    # A 960-bit membership filter fits the existing 256-character budget as hex.
    # Collisions only retain extra candidates for the exact Markdown search.
    mask = 0
    for character in characters:
        mask |= 1 << (ord(character) % 960)
    return None if mask.bit_count() == 960 else f"~{mask:x}"


def _session_view(row: Row) -> SessionView:
    return SessionView(
        SessionId(row["id"]),
        EnvironmentId(row["environment_id"]),
        row["name"],
        tuple(repository_names(row)),
        row["title"],
        row["created_at"],
        bool(row["deleting"]),
    )


def _timeline_entry(row: Row) -> SessionTimelineEntry:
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


async def _run_views(
    connection: Connection,
    params: tuple[str],
    run_id: str | None = None,
    *,
    after: int | None = None,
    previews: bool = False,
    instruction_window: int | None = None,
) -> tuple[RunView, ...]:
    values: tuple[str | int, ...] = params
    predicate = ""
    if run_id is not None:
        predicate = " = ?"
        values += (run_id,)
    elif after is not None:
        predicate = """ IN (SELECT e.run_id FROM run_events e JOIN runs changed ON changed.id = e.run_id
                             WHERE changed.session_id = ? AND e.id > ?)"""
        values += (*params, after)
    columns = "i.prompt AS prompt, NULL AS prompt_ref"
    join_run = ""
    if instruction_window is not None:
        cutoff = await connection.execute_fetchall(
            "SELECT rowid FROM runs WHERE session_id = ? ORDER BY rowid DESC LIMIT 1 OFFSET ?",
            (*params, instruction_window),
        )
        old = next(iter(cutoff), None)
        if old is not None:
            deferred = "r.rowid <= ? AND r.status = 'completed' AND length(CAST(i.prompt AS BLOB)) > 1024"
            columns = f"CASE WHEN {deferred} THEN substr(i.prompt,1,160) ELSE i.prompt END AS prompt, CASE WHEN {deferred} THEN i.id END AS prompt_ref"
            values = (int(old[0]), int(old[0]), *values)
            join_run = " JOIN runs r ON r.id = f.run_id"
    by_run: dict[RunId, list[InstructionDeliveryView]] = {}
    if not previews:
        inputs = await connection.execute_fetchall(
            f"""SELECT f.run_id, i.id, {columns}, f.delivered
               FROM run_follow_ups AS f JOIN instructions AS i ON i.id = f.instruction_id"""
            + join_run
            + " WHERE i.session_id = ?"
            + (" AND f.run_id" + predicate if predicate else "")
            + " ORDER BY f.rowid",
            values,
        )
        for row in inputs:
            by_run.setdefault(RunId(row["run_id"]), []).append(
                InstructionDeliveryView(
                    InstructionId(row["id"]),
                    row["prompt"],
                    bool(row["delivered"]),
                    InstructionId(row["prompt_ref"]) if row["prompt_ref"] else None,
                )
            )
    async with connection.execute(
        f"""SELECT r.id, {columns}, r.status, r.created_at
           FROM runs AS r JOIN instructions AS i ON i.id = r.initial_instruction_id
           WHERE r.session_id = ?"""
        + (" AND r.id" + predicate if predicate else "")
        + " ORDER BY r.rowid",
        values,
    ) as cursor:
        runs = [
            RunView(
                RunId(row["id"]),
                " ".join(row["prompt"].split())[:160] if previews else row["prompt"],
                cast(RunStatus, row["status"]),
                row["created_at"],
                tuple(by_run.get(RunId(row["id"]), [])),
                InstructionId(row["prompt_ref"]) if row["prompt_ref"] else None,
            )
            async for row in cursor
        ]
    return tuple(runs)


class SqliteSessionQueryService(SessionQueryService):
    def __init__(
        self,
        db: SqliteDatabase,
        detail_formats: Mapping[str, Literal["patch", "process"]] | None = None,
    ) -> None:
        self._db = db
        self._formats = json.dumps(dict(detail_formats or {}))

    async def list_sessions(self) -> list[SessionListItem]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                """SELECT s.id, s.environment_id, s.name, s.repositories, s.title, s.created_at, s.deleting,
                          active.status AS active_state,
                          (SELECT count(*) FROM runs
                           WHERE session_id = s.id AND status = 'queued') AS queued_runs,
                          (SELECT max((SELECT max(e.id) FROM run_events e WHERE e.run_id = r.id))
                           FROM runs r WHERE r.session_id = s.id) AS last_event_id
                   FROM sessions AS s
                   LEFT JOIN runs AS active ON active.id = s.active_run_id
                   ORDER BY s.created_at DESC, s.id DESC"""
            )
            return [
                SessionListItem(
                    _session_view(row),
                    cast(Literal["running", "stopping"] | None, row["active_state"]),
                    row["queued_runs"],
                    row["last_event_id"] or 0,
                )
                for row in rows
            ]

    async def runs(
        self, session_id: SessionId, after: int | None = None
    ) -> tuple[RunView, ...] | None:
        params = (session_id.value,)
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            exists = await connection.execute_fetchall(
                "SELECT 1 FROM sessions WHERE id = ?", params
            )
            if next(iter(exists), None) is None:
                return None
            return await _run_views(connection, params, after=after)

    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None:
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            runs = await _run_views(connection, (session_id.value,), run_id.value)
            return next(iter(runs), None)

    async def run_history(
        self,
        session_id: SessionId,
        run_id: RunId | None,
        cursor: int = 0,
        page_size: int | None = None,
        *,
        summarize_patches: bool = False,
    ) -> SessionDetail | None:
        params = (session_id.value,)
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            sessions = await connection.execute_fetchall(
                _session_columns + " WHERE id = ?", params
            )
            session = next(iter(sessions), None)
            if session is None:
                return None
            if run_id is None:
                latest = await connection.execute_fetchall(
                    "SELECT id FROM runs WHERE session_id = ? ORDER BY rowid DESC LIMIT 1",
                    params,
                )
                latest_row = next(iter(latest), None)
                if latest_row is None:
                    return SessionDetail(_session_view(session), (), ())
                run_id = RunId(latest_row["id"])
            runs = await _run_views(
                connection, params, run_id.value, previews=page_size is not None
            )
            if not runs:
                return SessionDetail(_session_view(session), (), ())
            values: tuple[str | int, ...] = (run_id.value, cursor)
            if page_size is not None:
                values += (page_size,)
            select = (
                await _summarized_timeline(connection)
                if summarize_patches
                else _timeline(False)
            )
            rows = await connection.execute_fetchall(
                select
                + " WHERE e.run_id = ? AND e.id > ? ORDER BY e.id"
                + (" LIMIT ?" if page_size is not None else ""),
                values,
            )
            timeline = tuple(_timeline_entry(row) for row in rows)
            through = None
            if page_size is not None and len(timeline) == page_size:
                last = await connection.execute_fetchall(
                    "SELECT max(id) FROM run_events WHERE run_id = ?", (run_id.value,)
                )
                last_id = int(next(iter(last))[0])
                if last_id > timeline[-1].cursor:
                    through = last_id
            return SessionDetail(_session_view(session), runs, timeline, through)

    async def instruction_text(
        self,
        session_id: SessionId,
        ids: list[str],
        characters_only: bool,
        *,
        bucketed: bool = False,
    ) -> dict[str, str | None]:
        placeholders = ", ".join("?" for _ in ids)
        result: dict[str, str | None] = {}
        async with self._db.connection() as connection:
            async with connection.execute(
                f"SELECT id, prompt FROM instructions WHERE session_id = ? AND id IN ({placeholders})",
                (session_id.value, *ids),
            ) as cursor:
                while rows := await cursor.fetchmany(8):
                    for row in rows:
                        result[row["id"]] = (
                            _search_characters(row["prompt"], bucketed)
                            if characters_only
                            else row["prompt"]
                        )
        return result

    async def message_bodies(
        self, session_id: SessionId, ids: list[int]
    ) -> dict[int, str]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                _message_sql(ids), (session_id.value, *ids)
            )
        return {row["id"]: row["text"] for row in rows}

    async def message_characters(
        self, session_id: SessionId, ids: list[int], *, bucketed: bool = False
    ) -> dict[int, str | None]:
        result: dict[int, str | None] = {}
        async with self._db.connection() as connection:
            async with connection.execute(
                _message_sql(ids), (session_id.value, *ids)
            ) as cursor:
                while rows := await cursor.fetchmany(8):
                    for row in rows:
                        result[row["id"]] = _search_characters(row["text"], bucketed)
        return result

    async def event(
        self, session_id: SessionId, event_id: int
    ) -> SessionTimelineEntry | None:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                _timeline(False) + " WHERE runs.session_id = ? AND e.id = ?",
                (session_id.value, event_id),
            )
            return next((_timeline_entry(row) for row in rows), None)

    async def patch(self, session_id: SessionId, event_id: int) -> str | None:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                """SELECT e.text FROM run_events e JOIN runs ON runs.id = e.run_id
                   WHERE e.id = ? AND runs.session_id = ?
                     AND e.kind IN ('diff', 'run_diff') AND e.detail IS NULL""",
                (event_id, session_id.value),
            )
            return next((row["text"] for row in rows), None)

    async def detail(
        self,
        session_id: SessionId,
        *,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        include_events: bool = True,
        run_previews: bool = False,
        defer_old_tools: bool = False,
        defer_old_instructions: bool = False,
        message_window: int | None = None,
    ) -> SessionDetail | None:
        params = (session_id.value,)
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            sessions = await connection.execute_fetchall(
                _session_columns + " WHERE id = ?", params
            )
            session_row = next(iter(sessions), None)
            if session_row is None:
                return None
            runs = await _run_views(
                connection,
                params,
                previews=run_previews,
                instruction_window=message_window
                if compact and defer_old_instructions and not run_previews
                else None,
            )
            if run_previews or not include_events:
                return SessionDetail(_session_view(session_row), runs, ())
            windowed = (
                compact
                and message_window is not None
                and 0 < message_window < len(runs)
            )
            bindings = {"session": session_id.value, "formats": self._formats}
            if windowed and message_window is not None:
                bindings["first_recent"] = runs[-message_window].id.value
            collapse_tools = windowed and defer_old_tools
            events = await connection.execute_fetchall(
                _timeline(defer_patches, compact, defer_patch_inputs, windowed=windowed)
                + " WHERE runs.session_id = :session"
                + (f" AND NOT ({_old_tools})" if collapse_tools else "")
                + (_visible_messages if compact else "")
                + " ORDER BY e.id",
                bindings,
            )
            timeline = (_timeline_entry(row) for row in events)
            if collapse_tools:
                summaries = await connection.execute_fetchall(
                    f"""SELECT e.run_id, max(e.id) AS cursor, count(*) AS count
                        FROM run_events e JOIN runs ON runs.id=e.run_id
                        WHERE runs.session_id=:session AND {_old_tools}
                        GROUP BY e.run_id ORDER BY cursor""",
                    bindings,
                )
                # Reuse the final tool event ID so the stream cursor remains monotonic.
                markers = (
                    SessionTimelineEntry(
                        row["cursor"],
                        RunId(row["run_id"]),
                        "tool_history",
                        str(row["count"]),
                        None,
                        None,
                    )
                    for row in summaries
                )
                timeline = merge(timeline, markers, key=attrgetter("cursor"))
            return SessionDetail(_session_view(session_row), runs, tuple(timeline))

    async def timeline_after(
        self,
        session_id: SessionId,
        cursor: int,
        *,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        run_id: RunId | None = None,
        through: int | None = None,
        tools_only: bool = False,
        summarize_patches: bool = False,
    ) -> list[SessionTimelineEntry] | None:
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            exists = await connection.execute_fetchall(
                "SELECT 1 FROM sessions WHERE id = ?", (session_id.value,)
            )
            if next(iter(exists), None) is None:
                return None
            values: dict[str, str | int] = {
                "session": session_id.value,
                "cursor": cursor,
                "formats": self._formats,
            }
            if run_id is not None:
                values["run"] = run_id.value
            if through is not None:
                values["through"] = through
            select = (
                await _summarized_timeline(connection)
                if summarize_patches and not (compact or defer_patches)
                else _timeline(defer_patches, compact, defer_patch_inputs)
            )
            rows = await connection.execute_fetchall(
                select
                + """
                WHERE runs.session_id = :session AND e.id > :cursor"""
                + (" AND e.run_id = :run" if run_id is not None else "")
                + (" AND e.id <= :through" if through is not None else "")
                + (f" AND {_tool_events}" if tools_only else "")
                + (_visible_messages if compact else "")
                + " ORDER BY e.id LIMIT 100",
                values,
            )
            return [_timeline_entry(row) for row in rows]

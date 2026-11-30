import json
from collections.abc import Mapping
from typing import Literal

from ...application.history import (
    HistoryQueryService,
    SessionTimelineEntry,
    search_characters,
)
from ...domain.run import RunId
from ...domain.session import SessionId
from ._database import SqliteDatabase
from ._rows import session_exists
from ._timeline_projection import (
    TOOL_EVENTS,
    VISIBLE_MESSAGES,
    summarized_timeline_sql,
    timeline_entry,
    timeline_sql,
)


def _message_sql(ids: list[int]) -> str:
    placeholders = ", ".join("?" for _ in ids)
    return f"""SELECT e.id, e.text FROM run_events e JOIN runs ON runs.id = e.run_id
               WHERE runs.session_id = ? AND e.id IN ({placeholders}) AND e.kind IN ('text', 'completed')"""


class SqliteHistoryQueryService(HistoryQueryService):
    def __init__(
        self,
        db: SqliteDatabase,
        detail_formats: Mapping[str, Literal["patch", "process"]] | None = None,
    ) -> None:
        self._db = db
        self._formats = json.dumps(dict(detail_formats or {}))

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
                            search_characters(row["prompt"], bucketed)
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
                        result[row["id"]] = search_characters(row["text"], bucketed)
        return result

    async def event(
        self, session_id: SessionId, event_id: int
    ) -> SessionTimelineEntry | None:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                timeline_sql(False) + " WHERE runs.session_id = ? AND e.id = ?",
                (session_id.value, event_id),
            )
            return next((timeline_entry(row) for row in rows), None)

    async def patch(self, session_id: SessionId, event_id: int) -> str | None:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                """SELECT e.text FROM run_events e JOIN runs ON runs.id = e.run_id
                   WHERE e.id = ? AND runs.session_id = ?
                     AND e.kind IN ('diff', 'run_diff') AND e.detail IS NULL""",
                (event_id, session_id.value),
            )
            return next((row["text"] for row in rows), None)

    async def timeline_after(
        self,
        session_id: SessionId,
        cursor: int,
        *,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        run_id: RunId | None = None,
        run_ids: tuple[RunId, ...] | None = None,
        through: int | None = None,
        tools_only: bool = False,
        summarize_patches: bool = False,
    ) -> list[SessionTimelineEntry] | None:
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            if not await session_exists(connection, session_id):
                return None
            values: dict[str, str | int] = {
                "session": session_id.value,
                "cursor": cursor,
                "formats": self._formats,
            }
            if run_id is not None:
                values["run"] = run_id.value
            if run_ids is not None:
                values["runs"] = json.dumps([run.value for run in run_ids])
            if through is not None:
                values["through"] = through
            select = (
                await summarized_timeline_sql(connection)
                if summarize_patches and not (compact or defer_patches)
                else timeline_sql(
                    defer_patches,
                    compact,
                    defer_patch_inputs,
                    defer_messages=compact and run_ids is not None,
                )
            )
            rows = await connection.execute_fetchall(
                select
                + """
                WHERE runs.session_id = :session AND e.id > :cursor"""
                + (" AND e.run_id = :run" if run_id is not None else "")
                + (
                    " AND e.run_id IN (SELECT value FROM json_each(:runs))"
                    if run_ids is not None
                    else ""
                )
                + (" AND e.id <= :through" if through is not None else "")
                + (f" AND {TOOL_EVENTS}" if tools_only else "")
                + (VISIBLE_MESSAGES if compact else "")
                + " ORDER BY e.id LIMIT 100",
                values,
            )
            return [timeline_entry(row) for row in rows]

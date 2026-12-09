import json
from collections.abc import Mapping
from typing import Literal

from sqlalchemy import bindparam, text
from xi_db import TOOL_EVENTS

from ...application.history import (
    HistoryQueryService,
    RunHistoryPage,
    SessionTimelineEntry,
    search_characters,
)
from ...domain.run import RunId
from ...domain.session import SessionId
from ._database import SqliteDatabase
from ._rows import fetch_rows, session_exists
from ._timeline_projection import (
    VISIBLE_MESSAGES,
    summarized_timeline_sql,
    timeline_entry,
    timeline_sql,
)

_timeline_page_size = 100


_INSTRUCTION_SQL = text(
    "SELECT id, prompt FROM instructions WHERE session_id = :session AND id IN :ids"
).bindparams(bindparam("ids", expanding=True))
_MESSAGE_SQL = text(
    """SELECT e.id, e.text FROM run_events e JOIN runs ON runs.id = e.run_id
       WHERE runs.session_id = :session AND e.id IN :ids AND e.kind IN ('text', 'completed')"""
).bindparams(bindparam("ids", expanding=True))
_BODY_BATCH_SIZE = 8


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
        result: dict[str, str | None] = {}
        async with self._db.connection() as connection:
            async with connection.stream(
                _INSTRUCTION_SQL, {"session": session_id.value, "ids": ids}
            ) as cursor:
                async for rows in cursor.mappings().partitions(_BODY_BATCH_SIZE):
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
            rows = await connection.execute(
                _MESSAGE_SQL, {"session": session_id.value, "ids": ids}
            )
            return {row["id"]: row["text"] for row in rows.mappings()}

    async def message_characters(
        self, session_id: SessionId, ids: list[int], *, bucketed: bool = False
    ) -> dict[int, str | None]:
        result: dict[int, str | None] = {}
        async with self._db.connection() as connection:
            async with connection.stream(
                _MESSAGE_SQL, {"session": session_id.value, "ids": ids}
            ) as cursor:
                async for rows in cursor.mappings().partitions(_BODY_BATCH_SIZE):
                    for row in rows:
                        result[row["id"]] = search_characters(row["text"], bucketed)
        return result

    async def event(
        self, session_id: SessionId, event_id: int
    ) -> SessionTimelineEntry | None:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                timeline_sql(False) + " WHERE runs.session_id = ? AND e.id = ?",
                (session_id.value, event_id),
            )
            return next((timeline_entry(row) for row in rows), None)

    async def patch(self, session_id: SessionId, event_id: int) -> str | None:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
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
        through: int | None = None,
        tools_only: bool = False,
        summarize_patches: bool = False,
    ) -> list[SessionTimelineEntry] | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            if not await session_exists(connection, session_id):
                return None
            values: dict[str, str | int] = {
                "session": session_id.value,
                "cursor": cursor,
                "formats": self._formats,
            }
            filters = ["runs.session_id = :session", "e.id > :cursor"]
            if run_id is not None:
                filters.append("e.run_id = :run")
                values["run"] = run_id.value
            if through is not None:
                filters.append("e.id <= :through")
                values["through"] = through
            if tools_only:
                filters.append(TOOL_EVENTS)
            if compact:
                filters.append(VISIBLE_MESSAGES)

            select = (
                await summarized_timeline_sql(connection)
                if summarize_patches and not (compact or defer_patches)
                else timeline_sql(
                    defer_patches,
                    compact,
                    defer_patch_inputs,
                )
            )
            rows = await fetch_rows(
                connection,
                select
                + " WHERE "
                + " AND ".join(filters)
                + " ORDER BY e.id LIMIT :limit",
                {**values, "limit": _timeline_page_size},
            )
            return [timeline_entry(row) for row in rows]

    async def read_run_history_page(
        self,
        session_id: SessionId,
        run_ids: tuple[RunId, ...],
        after: int,
        *,
        defer_patch_inputs: bool = False,
    ) -> RunHistoryPage | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            if not await session_exists(connection, session_id):
                return None
            rows = await fetch_rows(
                connection,
                timeline_sql(
                    False, True, defer_patch_inputs, defer_message_bodies="all"
                )
                + f""" WHERE runs.session_id = :session
                      AND e.run_id IN (SELECT value FROM json_each(:runs))
                      AND e.id > :after AND {VISIBLE_MESSAGES}
                      ORDER BY e.id LIMIT :limit""",
                {
                    "session": session_id.value,
                    "runs": json.dumps([run_id.value for run_id in run_ids]),
                    "after": after,
                    "formats": self._formats,
                    "limit": _timeline_page_size + 1,
                },
            )
            batch = tuple(rows)
            entries = tuple(timeline_entry(row) for row in batch[:_timeline_page_size])
            next_cursor = (
                entries[-1].cursor if len(batch) > _timeline_page_size else None
            )
            return RunHistoryPage(entries, next_cursor)

import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Literal, cast

from sqlalchemy import func, select
from sqlalchemy.engine import RowMapping as Row
from sqlalchemy.ext.asyncio import AsyncConnection
from xi_db import run_events, session_summaries
from xi_db import runs as run_table
from xi_db import sessions as session_table

from ...application.session import (
    ConversationPageRequest,
    SessionDetail,
    SessionListItem,
    SessionQueryService,
    SessionView,
)
from ...domain.environment import EnvironmentId
from ...domain.run import RunId
from ...domain.session import SessionId, SessionSummary
from ._conversation_page import read_conversation_page
from ._database import SqliteDatabase
from ._queries import fetch_rows, run_rowid
from ._rows import repository_names
from ._run_query_service import read_run_views
from ._timeline_projection import (
    VISIBLE_MESSAGES,
    summarized_timeline_sql,
    timeline_entry,
    timeline_sql,
)

_session_columns = (
    session_table.c.id,
    session_table.c.environment_id,
    session_table.c.name,
    session_table.c.repositories,
    session_table.c.title,
    session_table.c.created_at,
    session_table.c.deleting,
    session_summaries.c.title.label("summary_title"),
)
_session_from = session_table.outerjoin(
    session_summaries, session_summaries.c.session_id == session_table.c.id
)
_session_detail = select(
    *_session_columns, session_summaries.c.content.label("summary_content")
).select_from(_session_from)

_search_recent_runs = 50


async def _read_session(
    connection: AsyncConnection, session_id: SessionId
) -> Row | None:
    result = await connection.execute(
        _session_detail.where(session_table.c.id == session_id.value)
    )
    return result.mappings().one_or_none()


def _session_view(row: Row) -> SessionView:
    return SessionView(
        SessionId(row["id"]),
        EnvironmentId(row["environment_id"]),
        row["name"],
        tuple(repository_names(row)),
        row["title"],
        row["created_at"],
        bool(row["deleting"]),
        row["summary_title"],
    )


def _summary(row: Row) -> SessionSummary | None:
    if row["summary_content"] is None:
        return None
    return SessionSummary(row["summary_title"], row["summary_content"])


class SqliteSessionQueryService(SessionQueryService):
    def __init__(
        self,
        db: SqliteDatabase,
        detail_formats: Mapping[str, Literal["patch", "process"]] | None = None,
    ) -> None:
        self._db = db
        self._formats = json.dumps(dict(detail_formats or {}))

    async def list_sessions(self) -> list[SessionListItem]:
        active = run_table.alias("active")
        queued_runs = (
            select(func.count())
            .select_from(run_table)
            .where(
                run_table.c.session_id == session_table.c.id,
                run_table.c.status == "queued",
            )
            .correlate(session_table)
            .scalar_subquery()
        )
        last_run_event = (
            select(func.max(run_events.c.id))
            .where(run_events.c.run_id == run_table.c.id)
            .correlate(run_table)
            .scalar_subquery()
        )
        last_event = (
            select(func.max(last_run_event))
            .select_from(run_table)
            .where(run_table.c.session_id == session_table.c.id)
            .correlate(session_table)
            .scalar_subquery()
        )
        statement = (
            select(
                *_session_columns,
                active.c.status.label("active_state"),
                queued_runs.label("queued_runs"),
                last_event.label("last_event_id"),
            )
            .select_from(
                _session_from.outerjoin(
                    active, active.c.id == session_table.c.active_run_id
                )
            )
            .order_by(
                func.julianday(
                    func.coalesce(
                        session_table.c.updated_at, session_table.c.created_at
                    )
                ).desc(),
                session_table.c.created_at.desc(),
                session_table.c.id.desc(),
            )
        )
        async with self._db.connection() as connection:
            result = await connection.execute(statement)
            rows = result.mappings().all()
            return [
                SessionListItem(
                    _session_view(row),
                    cast(Literal["running", "stopping"] | None, row["active_state"]),
                    row["queued_runs"],
                    row["last_event_id"] or 0,
                )
                for row in rows
            ]

    async def run_history(
        self,
        session_id: SessionId,
        run_id: RunId | None,
        cursor: int = 0,
        page_size: int | None = None,
        *,
        summarize_patches: bool = False,
    ) -> SessionDetail | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            session = await _read_session(connection, session_id)
            if session is None:
                return None
            if run_id is None:
                latest_id = await connection.scalar(
                    select(run_table.c.id)
                    .where(run_table.c.session_id == session_id.value)
                    .order_by(run_rowid.desc())
                    .limit(1)
                )
                if latest_id is None:
                    return SessionDetail(_session_view(session), (), ())
                run_id = RunId(latest_id)
            runs = await read_run_views(
                connection,
                session_id.value,
                run_id.value,
                previews=page_size is not None,
            )
            if not runs:
                return SessionDetail(_session_view(session), (), ())
            values: tuple[str | int, ...] = (run_id.value, cursor)
            if page_size is not None:
                values += (page_size,)
            projection = (
                summarized_timeline_sql() if summarize_patches else timeline_sql(False)
            )
            rows = await fetch_rows(
                connection,
                projection
                + " WHERE e.run_id = ? AND e.id > ? ORDER BY e.id"
                + (" LIMIT ?" if page_size is not None else ""),
                values,
            )
            timeline = tuple(timeline_entry(row) for row in rows)
            through = None
            if page_size is not None and len(timeline) == page_size:
                last = await connection.execute(
                    select(func.max(run_events.c.id)).where(
                        run_events.c.run_id == run_id.value
                    )
                )
                last_id = int(last.scalar_one())
                if last_id > timeline[-1].cursor:
                    through = last_id
            return SessionDetail(_session_view(session), runs, timeline, through)

    async def full_history(self, session_id: SessionId) -> SessionDetail | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            row = await _read_session(connection, session_id)
            if row is None:
                return None
            runs = await read_run_views(connection, session_id.value)
            events = await fetch_rows(
                connection,
                timeline_sql(False) + " WHERE runs.session_id = :session ORDER BY e.id",
                {"session": session_id.value, "formats": self._formats},
            )
            return SessionDetail(
                _session_view(row),
                runs,
                tuple(timeline_entry(event) for event in events),
                summary=_summary(row),
            )

    async def conversation_page(
        self, session_id: SessionId, page: ConversationPageRequest
    ) -> SessionDetail | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            row = await _read_session(connection, session_id)
            if row is None:
                return None
            detail = await read_conversation_page(
                connection, _session_view(row), page, self._formats
            )
            return replace(detail, summary=_summary(row))

    async def search_index(self, session_id: SessionId) -> SessionDetail | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            row = await _read_session(connection, session_id)
            if row is None:
                return None
            runs = await read_run_views(
                connection, session_id.value, instruction_window=_search_recent_runs
            )
            bindings = {"session": session_id.value, "formats": self._formats}
            defer_message_bodies: Literal["older"] | None = None
            if len(runs) > _search_recent_runs:
                bindings["first_recent"] = runs[-_search_recent_runs].id.value
                defer_message_bodies = "older"
            events = await fetch_rows(
                connection,
                timeline_sql(
                    False, True, True, defer_message_bodies=defer_message_bodies
                )
                + " WHERE runs.session_id = :session"
                + " AND e.kind IN ('text', 'completed', 'follow_up_accepted')"
                + f" AND {VISIBLE_MESSAGES} ORDER BY e.id",
                bindings,
            )
            return SessionDetail(
                _session_view(row),
                runs,
                tuple(timeline_entry(event) for event in events),
            )

    async def changes_index(self, session_id: SessionId) -> SessionDetail | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            row = await _read_session(connection, session_id)
            if row is None:
                return None
            runs = await read_run_views(connection, session_id.value, previews=True)
            events = await fetch_rows(
                connection,
                timeline_sql(False, True)
                + """ WHERE runs.session_id = :session
                      AND e.kind IN ('diff', 'diff_summary', 'diff_unavailable',
                                     'run_diff', 'run_diff_summary', 'run_diff_unavailable')
                      ORDER BY e.id""",
                {"session": session_id.value, "formats": self._formats},
            )
            return SessionDetail(
                _session_view(row),
                runs,
                tuple(timeline_entry(event) for event in events),
            )

    async def run_index(self, session_id: SessionId) -> SessionDetail | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            row = await _read_session(connection, session_id)
            if row is None:
                return None
            runs = await read_run_views(connection, session_id.value, previews=True)
            return SessionDetail(_session_view(row), runs, (), summary=_summary(row))

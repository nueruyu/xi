import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Literal, cast

from sqlalchemy import func, select
from sqlalchemy.engine import RowMapping as Row
from xi_db import run_events, session_summaries
from xi_db import runs as run_table
from xi_db import sessions as session_table

from ...application.history import ToolHistorySummary
from ...application.session import (
    ConversationPageRequest,
    ConversationStart,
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
from ._rows import fetch_rows, repository_names
from ._run_query_service import read_run_views
from ._timeline_projection import (
    OLD_TOOLS,
    RECENT_RUN_ROWID,
    TOOL_HISTORY_COUNTS,
    VISIBLE_MESSAGES,
    summarized_timeline_sql,
    timeline_entry,
    timeline_sql,
    tool_history_summary,
)
from ._tool_history_groups import with_tool_history_groups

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

_active_run_statuses = ("queued", "running", "stopping")

_recent_or_required_activity = f"""(
    runs.rowid >= {RECENT_RUN_ROWID}
    OR runs.status IN (SELECT value FROM json_each(:active_run_statuses))
    OR e.kind IN ('diff', 'diff_summary', 'diff_unavailable',
                  'run_diff', 'run_diff_summary', 'run_diff_unavailable')
)"""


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
        params = (session_id.value,)
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            result = await connection.execute(
                _session_detail.where(session_table.c.id == session_id.value)
            )
            session = result.mappings().one_or_none()
            if session is None:
                return None
            if run_id is None:
                latest = await fetch_rows(
                    connection,
                    "SELECT id FROM runs WHERE session_id = ? ORDER BY rowid DESC LIMIT 1",
                    params,
                )
                latest_row = next(iter(latest), None)
                if latest_row is None:
                    return SessionDetail(_session_view(session), (), ())
                run_id = RunId(latest_row["id"])
            runs = await read_run_views(
                connection, params, run_id.value, previews=page_size is not None
            )
            if not runs:
                return SessionDetail(_session_view(session), (), ())
            values: tuple[str | int, ...] = (run_id.value, cursor)
            if page_size is not None:
                values += (page_size,)
            select = (
                summarized_timeline_sql() if summarize_patches else timeline_sql(False)
            )
            rows = await fetch_rows(
                connection,
                select
                + " WHERE e.run_id = ? AND e.id > ? ORDER BY e.id"
                + (" LIMIT ?" if page_size is not None else ""),
                values,
            )
            timeline = tuple(timeline_entry(row) for row in rows)
            through = None
            if page_size is not None and len(timeline) == page_size:
                last = await connection.exec_driver_sql(
                    "SELECT max(id) FROM run_events WHERE run_id = ?", (run_id.value,)
                )
                last_id = int(last.scalar())
                if last_id > timeline[-1].cursor:
                    through = last_id
            return SessionDetail(_session_view(session), runs, timeline, through)

    async def detail(
        self,
        session_id: SessionId,
        *,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        include_events: bool = True,
        run_previews: bool = False,
        changes_index: bool = False,
        defer_old_tools: bool = False,
        defer_old_instructions: bool = False,
        limit_activity: bool = False,
        message_window: int | None = None,
        page: ConversationPageRequest | None = None,
    ) -> SessionDetail | None:
        params = (session_id.value,)
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            result = await connection.execute(
                _session_detail.where(session_table.c.id == session_id.value)
            )
            session_row = result.mappings().one_or_none()
            if session_row is None:
                return None
            summary = _summary(session_row)
            if page is not None:
                detail = await read_conversation_page(
                    connection, _session_view(session_row), page, self._formats
                )
                return replace(detail, summary=summary)
            runs = await read_run_views(
                connection,
                params,
                previews=run_previews or changes_index,
                instruction_window=message_window
                if compact and defer_old_instructions and not run_previews
                else None,
            )
            if changes_index:
                rows = await fetch_rows(
                    connection,
                    timeline_sql(False, True)
                    + """ WHERE runs.session_id = :session
                          AND e.kind IN ('diff', 'diff_summary', 'diff_unavailable',
                                         'run_diff', 'run_diff_summary', 'run_diff_unavailable')
                          ORDER BY e.id""",
                    {"session": session_id.value, "formats": self._formats},
                )
                return SessionDetail(
                    _session_view(session_row),
                    runs,
                    tuple(timeline_entry(row) for row in rows),
                    summary=summary,
                )
            if run_previews or not include_events:
                return SessionDetail(
                    _session_view(session_row), runs, (), summary=summary
                )
            bindings = {"session": session_id.value, "formats": self._formats}
            filters = ["runs.session_id = :session"]
            if compact:
                filters.append(VISIBLE_MESSAGES)

            defer_message_bodies: Literal["older"] | None = None
            summarize_old_tools = False
            first_recent = 0
            if (
                compact
                and message_window is not None
                and 0 < message_window < len(runs)
            ):
                first_recent = len(runs) - message_window
                bindings["first_recent"] = runs[first_recent].id.value
                defer_message_bodies = "older"
                if limit_activity:
                    filters.append(_recent_or_required_activity)
                    bindings["active_run_statuses"] = json.dumps(_active_run_statuses)
                elif defer_old_tools:
                    filters.append(f"NOT ({OLD_TOOLS})")
                    summarize_old_tools = True

            events = await fetch_rows(
                connection,
                timeline_sql(
                    defer_patches,
                    compact,
                    defer_patch_inputs,
                    defer_message_bodies=defer_message_bodies,
                )
                + " WHERE "
                + " AND ".join(filters)
                + " ORDER BY e.id",
                bindings,
            )
            tool_history_summaries: tuple[ToolHistorySummary, ...] = ()
            if summarize_old_tools:
                summaries = await fetch_rows(
                    connection,
                    f"""SELECT e.run_id, max(e.id) AS cursor, {TOOL_HISTORY_COUNTS}
                        FROM run_events e JOIN runs ON runs.id=e.run_id
                        WHERE runs.session_id=:session AND {OLD_TOOLS}
                        GROUP BY e.run_id ORDER BY cursor""",
                    bindings,
                )
                tool_history_summaries = tuple(
                    await with_tool_history_groups(
                        connection, [tool_history_summary(row) for row in summaries]
                    )
                )
            start = None
            if compact and limit_activity:
                # This is the live high-water mark of the SQLite snapshot, even if
                # its last event belongs to an old run omitted from the response.
                marks = await connection.exec_driver_sql(
                    """SELECT coalesce(max((SELECT max(e.id) FROM run_events e WHERE e.run_id = r.id)), 0)
                       FROM runs r WHERE r.session_id = ?""",
                    params,
                )
                start = ConversationStart(
                    tuple(
                        run.id
                        for index, run in enumerate(runs)
                        if index >= first_recent or run.status in _active_run_statuses
                    ),
                    int(marks.scalar()),
                )
            return SessionDetail(
                _session_view(session_row),
                runs,
                tuple(timeline_entry(row) for row in events),
                conversation_start=start,
                tool_history_summaries=tool_history_summaries,
                summary=summary,
            )

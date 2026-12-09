import json
from collections.abc import Mapping
from typing import Literal, cast

from sqlalchemy.engine import RowMapping as Row
from sqlalchemy.ext.asyncio import AsyncConnection
from xi_db import TOOL_EVENTS

from ...application.exceptions import NotFoundError
from ...application.history import ToolHistorySummary
from ...application.run import RunView
from ...application.session import (
    ConversationPage,
    ConversationPageRequest,
    ConversationStart,
    SessionDetail,
    SessionView,
)
from ...domain.run import RunId
from ._rows import fetch_rows
from ._run_query_service import read_run_views, read_session_usage
from ._timeline_projection import (
    TOOL_HISTORY_COUNTS,
    VISIBLE_MESSAGES,
    timeline_entry,
    timeline_sql,
    tool_history_summary,
)
from ._tool_history_groups import with_tool_history_groups

_max_runs = 50
_page_budget = 256 * 1024
_tool_detail_budget = 64 * 1024
_workspace_changes = "('diff', 'diff_summary', 'diff_unavailable')"


async def _candidates(
    connection: AsyncConnection, session_id: str, page: ConversationPageRequest
) -> list[Row]:
    if page.anchor is None:
        boundary = ""
        params: tuple[str | int, ...] = (session_id, _max_runs)
    else:
        matches = await fetch_rows(
            connection,
            "SELECT rowid FROM runs WHERE session_id = ? AND id = ?",
            (session_id, page.anchor.value),
        )
        match = next(iter(matches), None)
        if match is None:
            raise NotFoundError("Run not found.")
        operator = {"before": "<", "after": ">", "at": ">=", "latest": ">="}[
            page.direction
        ]
        boundary = f" AND rowid {operator} ?"
        params = (session_id, int(match["rowid"]), _max_runs)
    order = "ASC" if page.direction in ("after", "at") else "DESC"
    return list(
        await fetch_rows(
            connection,
            f"SELECT id, rowid FROM runs WHERE session_id = ?{boundary} ORDER BY rowid {order} LIMIT ?",
            params,
        )
    )


def _run_bytes(run: RunView) -> int:
    return (
        512
        + len(run.prompt.encode())
        + sum(128 + len(item.prompt.encode()) for item in run.follow_ups)
    )


async def read_conversation_page(
    connection: AsyncConnection,
    session: SessionView,
    page: ConversationPageRequest,
    formats: str,
) -> SessionDetail:
    session_id = session.id.value
    candidates = await _candidates(connection, session_id, page)
    run_ids = tuple(str(row["id"]) for row in candidates)
    runs = {
        run.id.value: run
        for run in await read_run_views(
            connection, (session_id,), run_ids=run_ids, defer_long_instructions=True
        )
    }
    select = (
        timeline_sql(False, True, True, defer_message_bodies="all")
        + " WHERE e.run_id IN (SELECT value FROM json_each(:ids)) AND "
        + VISIBLE_MESSAGES
    )
    # Weigh the compact projection in SQLite before materializing its rows.
    weights = await fetch_rows(
        connection,
        f"""SELECT e.run_id, ({TOOL_EVENTS}) AS tool, max(e.id) AS cursor, {TOOL_HISTORY_COUNTS},
                   sum(192 + length(CAST(coalesce(e.text, '') AS BLOB))
                       + length(CAST(coalesce(e.detail, '') AS BLOB))) AS bytes
            FROM ({select}) e GROUP BY e.run_id, tool""",
        {"formats": formats, "ids": json.dumps(run_ids)},
    )
    event_sizes = {
        row["run_id"]: int(row["bytes"]) for row in weights if not row["tool"]
    }
    tool_sizes = {row["run_id"]: row for row in weights if row["tool"]}
    deferred = {
        summary.run_id.value: summary
        for summary in await with_tool_history_groups(
            connection,
            [
                tool_history_summary(row)
                for run_id, row in tool_sizes.items()
                if int(row["bytes"]) > _tool_detail_budget
                and runs[run_id].status not in ("queued", "running", "stopping")
            ],
        )
    }
    chosen: list[Row] = []
    summaries: list[ToolHistorySummary] = []
    size = 0
    for row in candidates:
        run = runs[row["id"]]
        tools = tool_sizes.get(run.id.value)
        summary = deferred.get(run.id.value)
        weight = (
            _run_bytes(run)
            + event_sizes.get(run.id.value, 0)
            + (
                192 + 128 * len(summary.groups)
                if summary is not None
                else int(tools["bytes"])
                if tools is not None
                else 0
            )
        )
        # A run stays intact, even if its compact history alone exceeds the target.
        if chosen and size + weight > _page_budget:
            break
        chosen.append(row)
        size += weight
        if summary is not None:
            summaries.append(summary)
    chosen.sort(key=lambda row: int(row["rowid"]))
    ids = tuple(str(row["id"]) for row in chosen)

    first = int(chosen[0]["rowid"]) if chosen else 0
    counts = next(
        iter(
            await fetch_rows(
                connection,
                """SELECT count(*) AS total, count(*) FILTER (WHERE rowid < ?) AS earlier,
                  count(*) FILTER (WHERE status = 'queued') AS queued
           FROM runs WHERE session_id = ?""",
                (first, session_id),
            )
        )
    )
    records = await _page_records(connection, session_id, page, formats, ids, summaries)

    cursor = 0
    usage = None
    active = None
    if page.direction == "latest":
        marks = await connection.exec_driver_sql(
            """SELECT coalesce(max((SELECT max(e.id) FROM run_events e WHERE e.run_id = r.id)), 0)
               FROM runs r WHERE r.session_id = ?""",
            (session_id,),
        )
        cursor = int(marks.scalar())
        usage = await read_session_usage(connection, session_id)
        active_rows = await fetch_rows(
            connection,
            """SELECT r.id, r.status FROM sessions s JOIN runs r ON r.id = s.active_run_id
               WHERE s.id = ? AND r.status IN ('running', 'stopping')""",
            (session_id,),
        )
        active = next(iter(active_rows), None)

    return SessionDetail(
        session,
        tuple(runs[id] for id in ids),
        tuple(timeline_entry(record) for record in records),
        conversation_start=ConversationStart(tuple(RunId(id) for id in ids), cursor),
        tool_history_summaries=tuple(summaries),
        conversation_page=ConversationPage(
            int(counts["earlier"]) + 1,
            int(counts["total"]),
            RunId(active["id"]) if active else None,
            cast(Literal["running", "stopping"], active["status"]) if active else None,
            int(counts["queued"]),
            usage,
        ),
    )


async def _page_records(
    connection: AsyncConnection,
    session_id: str,
    page: ConversationPageRequest,
    formats: str,
    ids: tuple[str, ...],
    summaries: list[ToolHistorySummary],
) -> list[Row]:
    bindings: Mapping[str, str] = {
        "ids": json.dumps(ids),
        "summarized": json.dumps([item.run_id.value for item in summaries]),
        "formats": formats,
        "session": session_id,
    }
    selected = (
        """(e.run_id IN (SELECT value FROM json_each(:ids))
        AND NOT (e.run_id IN (SELECT value FROM json_each(:summarized)) AND """
        + TOOL_EVENTS
        + "))"
    )
    # The workspace comparison is independent of whether its last run is visible.
    if page.direction == "latest":
        selected += f""" OR e.id IN (
            SELECT max(d.id) FROM run_events d JOIN runs r ON r.id = d.run_id
            WHERE r.session_id = :session AND d.kind IN {_workspace_changes}
            GROUP BY d.repository
        )"""
    return list(
        await fetch_rows(
            connection,
            timeline_sql(False, True, True, defer_message_bodies="all")
            + f" WHERE ({selected}) AND {VISIBLE_MESSAGES} ORDER BY e.id",
            bindings,
        )
    )

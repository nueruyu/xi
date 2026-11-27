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
from ._rows import repository_names

_session_columns = "SELECT id, environment_id, name, repositories, title, created_at, deleting FROM sessions"


def _timeline(defer_patches: bool) -> str:
    columns = "e.*"
    if defer_patches:
        columns = """e.id, e.run_id, e.kind, e.repository, e.tool_call_id, e.observed_at,
            CASE WHEN e.kind IN ('diff', 'run_diff') THEN '' ELSE e.text END AS text,
            CASE WHEN e.kind IN ('diff', 'run_diff') AND e.detail IS NULL
                 THEN 'deferred' ELSE e.detail END AS detail"""
    return f"SELECT {columns} FROM run_events e JOIN runs ON runs.id = e.run_id"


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
    )


async def _run_views(connection: Connection, params: tuple[str]) -> tuple[RunView, ...]:
    runs = await connection.execute_fetchall(
        """SELECT r.id, i.prompt, r.status, r.created_at
           FROM runs AS r JOIN instructions AS i ON i.id = r.initial_instruction_id
           WHERE r.session_id = ? ORDER BY r.rowid""",
        params,
    )
    inputs = await connection.execute_fetchall(
        """SELECT f.run_id, i.id, i.prompt, f.delivered
           FROM run_follow_ups AS f JOIN instructions AS i ON i.id = f.instruction_id
           WHERE i.session_id = ? ORDER BY f.rowid""",
        params,
    )
    by_run: dict[RunId, list[InstructionDeliveryView]] = {}
    for row in inputs:
        by_run.setdefault(RunId(row["run_id"]), []).append(
            InstructionDeliveryView(
                InstructionId(row["id"]), row["prompt"], bool(row["delivered"])
            )
        )
    return tuple(
        RunView(
            RunId(row["id"]),
            row["prompt"],
            cast(RunStatus, row["status"]),
            row["created_at"],
            tuple(by_run.get(RunId(row["id"]), [])),
        )
        for row in runs
    )


class SqliteSessionQueryService(SessionQueryService):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def list_sessions(self) -> list[SessionListItem]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                """SELECT s.id, s.environment_id, s.name, s.repositories, s.title, s.created_at, s.deleting,
                          active.status AS active_state,
                          (SELECT count(*) FROM runs
                           WHERE session_id = s.id AND status = 'queued') AS queued_runs
                   FROM sessions AS s
                   LEFT JOIN runs AS active ON active.id = s.active_run_id
                   ORDER BY s.created_at DESC, s.id DESC"""
            )
            return [
                SessionListItem(
                    _session_view(row),
                    cast(Literal["running", "stopping"] | None, row["active_state"]),
                    row["queued_runs"],
                )
                for row in rows
            ]

    async def runs(self, session_id: SessionId) -> tuple[RunView, ...] | None:
        params = (session_id.value,)
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            exists = await connection.execute_fetchall(
                "SELECT 1 FROM sessions WHERE id = ?", params
            )
            if next(iter(exists), None) is None:
                return None
            return await _run_views(connection, params)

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
        self, session_id: SessionId, *, defer_patches: bool = False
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
            runs = await _run_views(connection, params)
            events = await connection.execute_fetchall(
                _timeline(defer_patches) + " WHERE runs.session_id = ? ORDER BY e.id",
                params,
            )
            return SessionDetail(
                _session_view(session_row),
                runs,
                tuple(_timeline_entry(row) for row in events),
            )

    async def timeline_after(
        self, session_id: SessionId, cursor: int, *, defer_patches: bool = False
    ) -> list[SessionTimelineEntry] | None:
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            exists = await connection.execute_fetchall(
                "SELECT 1 FROM sessions WHERE id = ?", (session_id.value,)
            )
            if next(iter(exists), None) is None:
                return None
            rows = await connection.execute_fetchall(
                _timeline(defer_patches)
                + """
                WHERE runs.session_id = ? AND e.id > ?
                ORDER BY e.id LIMIT 100""",
                (session_id.value, cursor),
            )
            return [_timeline_entry(row) for row in rows]

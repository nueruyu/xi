from typing import cast

from aiosqlite import Row

from ...application.run import InstructionDeliveryView, RunView
from ...application.session import (
    SessionDetail,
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
_timeline = (
    "SELECT run_events.* FROM run_events JOIN runs ON runs.id = run_events.run_id"
)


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
    )


class SqliteSessionQueryService(SessionQueryService):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def list_sessions(self) -> list[SessionView]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                _session_columns + " ORDER BY created_at DESC, id DESC"
            )
            return [_session_view(row) for row in rows]

    async def detail(self, session_id: SessionId) -> SessionDetail | None:
        params = (session_id.value,)
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            sessions = await connection.execute_fetchall(
                _session_columns + " WHERE id = ?", params
            )
            session_row = next(iter(sessions), None)
            if session_row is None:
                return None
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
            events = await connection.execute_fetchall(
                _timeline + " WHERE runs.session_id = ? ORDER BY run_events.id", params
            )
            return SessionDetail(
                _session_view(session_row),
                tuple(
                    RunView(
                        RunId(row["id"]),
                        row["prompt"],
                        cast(RunStatus, row["status"]),
                        row["created_at"],
                        tuple(by_run.get(RunId(row["id"]), [])),
                    )
                    for row in runs
                ),
                tuple(_timeline_entry(row) for row in events),
            )

    async def timeline_after(
        self, session_id: SessionId, cursor: int
    ) -> list[SessionTimelineEntry] | None:
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            exists = await connection.execute_fetchall(
                "SELECT 1 FROM sessions WHERE id = ?", (session_id.value,)
            )
            if next(iter(exists), None) is None:
                return None
            rows = await connection.execute_fetchall(
                _timeline
                + """
                WHERE runs.session_id = ? AND run_events.id > ?
                ORDER BY run_events.id LIMIT 100""",
                (session_id.value, cursor),
            )
            return [_timeline_entry(row) for row in rows]

from ...application.sessions import SessionDetailQueryResult, SessionQueries
from ...domain.session import RunEvent, Session
from ._database import SqliteDatabase
from ._repositories import event_from_row, run_details, run_from_row, session_from_row

_event_columns = (
    "SELECT run_events.* FROM run_events JOIN runs ON runs.id = run_events.run_id"
)


class SqliteSessionQueries(SessionQueries):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def list_sessions(self) -> list[Session]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                "SELECT * FROM sessions ORDER BY created_at DESC, id DESC"
            )
            return [session_from_row(row) for row in rows]

    async def detail(self, session_id: str) -> SessionDetailQueryResult | None:
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            sessions = await connection.execute_fetchall(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            )
            session = next(iter(sessions), None)
            if session is None:
                return None
            runs = await connection.execute_fetchall(
                run_details + " WHERE r.session_id = ? ORDER BY r.rowid",
                (session_id,),
            )
            events = await connection.execute_fetchall(
                _event_columns + " WHERE runs.session_id = ? ORDER BY run_events.id",
                (session_id,),
            )
            return SessionDetailQueryResult(
                session_from_row(session),
                [run_from_row(row) for row in runs],
                [event_from_row(row) for row in events],
            )

    async def events_after(self, session_id: str, cursor: int) -> list[RunEvent]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                _event_columns
                + """
                WHERE runs.session_id = ? AND run_events.id > ?
                ORDER BY run_events.id LIMIT 100""",
                (session_id, cursor),
            )
            return [event_from_row(row) for row in rows]

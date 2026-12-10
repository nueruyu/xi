from ...domain.run import RunId
from ...domain.session import (
    SessionId,
    SessionSummary,
    SessionSummaryCheckpoint,
    SessionSummaryRepository,
)
from ._database import SqliteDatabase
from ._rows import fetch_rows

_PENDING_RUNS = """SELECT sessions.id AS session_id, candidate.id AS run_id
    FROM sessions
    LEFT JOIN session_summaries summary ON summary.session_id = sessions.id
    LEFT JOIN runs checkpoint ON checkpoint.id = summary.last_run_id
    JOIN runs candidate ON candidate.rowid = (
        SELECT max(r.rowid) FROM runs r
        WHERE r.session_id = sessions.id
          AND r.rowid > coalesce(checkpoint.rowid, 0)
          AND r.summary_title IS NOT NULL AND r.summary IS NOT NULL
    )
    WHERE sessions.deleting = 0"""


class SqliteSessionSummaryRepository(SessionSummaryRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def update_title(self, session_id: SessionId, title: str) -> None:
        async with self._db.write_connection() as connection:
            await connection.exec_driver_sql(
                """INSERT INTO session_summaries (session_id, title, content)
                   SELECT id, ?, '' FROM sessions WHERE id = ? AND deleting = 0
                   ON CONFLICT (session_id) DO UPDATE SET title = excluded.title""",
                (title, session_id.value),
            )

    async def checkpoint(
        self, session_id: SessionId
    ) -> SessionSummaryCheckpoint | None:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                """SELECT last_run_id, title, content FROM session_summaries
                   WHERE session_id = ?""",
                (session_id.value,),
            )
        row = next(iter(rows), None)
        if row is None:
            return None
        return SessionSummaryCheckpoint(
            RunId(row["last_run_id"]) if row["last_run_id"] is not None else None,
            SessionSummary(row["title"], row["content"]),
        )

    async def pending_run(self, session_id: SessionId) -> RunId | None:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                _PENDING_RUNS + " AND sessions.id = ?",
                (session_id.value,),
            )
        row = next(iter(rows), None)
        return RunId(row["run_id"]) if row is not None else None

    async def pending_sessions(self) -> dict[SessionId, RunId]:
        async with self._db.connection() as connection:
            rows = await fetch_rows(connection, _PENDING_RUNS)
        return {SessionId(row["session_id"]): RunId(row["run_id"]) for row in rows}

    async def advance(
        self,
        session_id: SessionId,
        run_id: RunId,
        content: str,
        *,
        after: RunId | None,
    ) -> None:
        previous = await self.checkpoint(session_id)
        if (previous.run_id if previous is not None else None) != after:
            return
        async with self._db.write_connection() as connection:
            await connection.exec_driver_sql(
                """INSERT INTO session_summaries (session_id, last_run_id, content)
                   SELECT sessions.id, runs.id, ?
                   FROM sessions JOIN runs ON runs.session_id = sessions.id
                   WHERE sessions.id = ? AND sessions.deleting = 0 AND runs.id = ?
                     AND runs.summary_title IS NOT NULL AND runs.summary IS NOT NULL
                   ON CONFLICT (session_id) DO UPDATE SET
                       last_run_id = excluded.last_run_id,
                       content = excluded.content""",
                (
                    content,
                    session_id.value,
                    run_id.value,
                ),
            )

from ...domain.run import RunId, RunSummary
from ...domain.session import (
    SessionId,
    SessionSummary,
    SessionSummaryCheckpoint,
    SessionSummaryInput,
    SessionSummaryRepository,
)
from ._database import SqliteDatabase
from ._rows import fetch_rows


class SqliteSessionSummaries(SessionSummaryRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def initial_prompt(self, session_id: SessionId) -> tuple[RunId, str] | None:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                """SELECT runs.id, instructions.prompt
                   FROM sessions
                   JOIN runs ON runs.session_id = sessions.id
                   JOIN instructions ON instructions.id = runs.initial_instruction_id
                   WHERE sessions.id = ? AND sessions.deleting = 0
                     AND NOT EXISTS (
                         SELECT 1 FROM session_summaries WHERE session_id = sessions.id
                     )
                     AND NOT EXISTS (
                         SELECT 1 FROM session_summary_inputs WHERE session_id = sessions.id
                     )
                   ORDER BY runs.rowid LIMIT 1""",
                (session_id.value,),
            )
        row = next(iter(rows), None)
        return (RunId(row["id"]), row["prompt"]) if row is not None else None

    async def initialize(self, session_id: SessionId, summary: SessionSummary) -> None:
        async with self._db.write_connection() as connection:
            await connection.exec_driver_sql(
                """INSERT INTO session_summaries (session_id, title, content)
                   SELECT id, ?, ? FROM sessions WHERE id = ? AND deleting = 0
                   ON CONFLICT (session_id) DO NOTHING""",
                (summary.title, summary.content, session_id.value),
            )

    async def checkpoint(
        self, session_id: SessionId
    ) -> SessionSummaryCheckpoint | None:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                """SELECT incoming.run_id, summary.title, summary.content
                   FROM session_summaries summary
                   LEFT JOIN session_summary_inputs incoming ON incoming.id = summary.through_input_id
                   WHERE summary.session_id = ?""",
                (session_id.value,),
            )
        row = next(iter(rows), None)
        if row is None:
            return None
        return SessionSummaryCheckpoint(
            RunId(row["run_id"]) if row["run_id"] is not None else None,
            SessionSummary(row["title"], row["content"]),
        )

    async def next_input(self, session_id: SessionId) -> SessionSummaryInput | None:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                """SELECT incoming.run_id, runs.created_at, runs.summary_title, runs.summary
                   FROM sessions
                   LEFT JOIN session_summaries summary ON summary.session_id = sessions.id
                   JOIN session_summary_inputs incoming
                     ON incoming.session_id = sessions.id
                     AND incoming.id > coalesce(summary.through_input_id, 0)
                   JOIN runs ON runs.id = incoming.run_id
                   WHERE sessions.id = ? AND sessions.deleting = 0
                   ORDER BY incoming.id LIMIT 1""",
                (session_id.value,),
            )
        row = next(iter(rows), None)
        if row is None:
            return None
        return SessionSummaryInput(
            RunId(row["run_id"]),
            row["created_at"],
            RunSummary(row["summary_title"], row["summary"]),
        )

    async def pending_sessions(self) -> dict[SessionId, RunId]:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                """SELECT sessions.id AS session_id, incoming.run_id
                   FROM sessions
                   LEFT JOIN session_summaries summary ON summary.session_id = sessions.id
                   JOIN session_summary_inputs incoming ON incoming.id = (
                       SELECT min(candidate.id) FROM session_summary_inputs candidate
                       WHERE candidate.session_id = sessions.id
                         AND candidate.id > coalesce(summary.through_input_id, 0)
                   )
                   WHERE sessions.deleting = 0""",
            )
        return {SessionId(row["session_id"]): RunId(row["run_id"]) for row in rows}

    async def advance(
        self,
        session_id: SessionId,
        checkpoint: SessionSummaryCheckpoint,
        *,
        after: RunId | None,
    ) -> None:
        if checkpoint.run_id is None:
            raise ValueError("An advanced summary must identify its source Run.")
        previous = await self.checkpoint(session_id)
        if (previous.run_id if previous is not None else None) != after:
            return
        async with self._db.write_connection() as connection:
            await connection.exec_driver_sql(
                """INSERT INTO session_summaries (session_id, through_input_id, title, content)
                   SELECT sessions.id, incoming.id, ?, ?
                   FROM sessions
                   JOIN session_summary_inputs incoming ON incoming.session_id = sessions.id
                   WHERE sessions.id = ? AND sessions.deleting = 0 AND incoming.run_id = ?
                   ON CONFLICT (session_id) DO UPDATE SET
                       through_input_id = excluded.through_input_id,
                       title = excluded.title,
                       content = excluded.content""",
                (
                    checkpoint.summary.title,
                    checkpoint.summary.content,
                    session_id.value,
                    checkpoint.run_id.value,
                ),
            )

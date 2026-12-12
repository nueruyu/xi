from sqlalchemy import literal, select
from sqlalchemy.dialects.sqlite import insert
from xi_db import runs, session_summaries, sessions

from ...domain.run import RunId
from ...domain.session import (
    SessionId,
    SessionSummary,
    SessionSummaryCheckpoint,
    SessionSummaryRepository,
)
from ._database import SqliteDatabase


class SqliteSessionSummaryRepository(SessionSummaryRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def update_title(self, session_id: SessionId, title: str) -> None:
        statement = insert(session_summaries).from_select(
            ["session_id", "title", "content"],
            select(sessions.c.id, literal(title), literal("")).where(
                sessions.c.id == session_id.value, sessions.c.deleting == 0
            ),
        )
        async with self._db.write_connection() as connection:
            await connection.execute(
                statement.on_conflict_do_update(
                    index_elements=[session_summaries.c.session_id],
                    set_={"title": statement.excluded.title},
                )
            )

    async def checkpoint(
        self, session_id: SessionId
    ) -> SessionSummaryCheckpoint | None:
        async with self._db.connection() as connection:
            result = await connection.execute(
                select(session_summaries).where(
                    session_summaries.c.session_id == session_id.value
                )
            )
            row = result.mappings().one_or_none()
        if row is None:
            return None
        return SessionSummaryCheckpoint(
            RunId(row["last_run_id"]) if row["last_run_id"] is not None else None,
            SessionSummary(row["title"], row["content"]),
        )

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
        statement = insert(session_summaries).from_select(
            ["session_id", "last_run_id", "content"],
            select(sessions.c.id, runs.c.id, literal(content))
            .select_from(sessions.join(runs, runs.c.session_id == sessions.c.id))
            .where(
                sessions.c.id == session_id.value,
                sessions.c.deleting == 0,
                runs.c.id == run_id.value,
                runs.c.summary_title.is_not(None),
                runs.c.summary.is_not(None),
            ),
        )
        async with self._db.write_connection() as connection:
            await connection.execute(
                statement.on_conflict_do_update(
                    index_elements=[session_summaries.c.session_id],
                    set_={
                        "last_run_id": statement.excluded.last_run_id,
                        "content": statement.excluded.content,
                    },
                )
            )

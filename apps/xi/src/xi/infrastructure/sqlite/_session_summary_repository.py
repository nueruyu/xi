from collections.abc import Callable

from sqlalchemy import Integer, func, literal, literal_column, select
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

_checkpoint = runs.alias("checkpoint")
_candidate = runs.alias("candidate")
_latest_pending_row = (
    select(func.max(literal_column("runs.rowid", Integer)))
    .where(
        runs.c.session_id == sessions.c.id,
        literal_column("runs.rowid", Integer)
        > func.coalesce(literal_column("checkpoint.rowid", Integer), 0),
        runs.c.summary_title.is_not(None),
        runs.c.summary.is_not(None),
    )
    .correlate(sessions, _checkpoint)
    .scalar_subquery()
)
_PENDING_RUNS = (
    select(sessions.c.id.label("session_id"), _candidate.c.id.label("run_id"))
    .select_from(
        sessions.outerjoin(
            session_summaries, session_summaries.c.session_id == sessions.c.id
        )
        .outerjoin(_checkpoint, _checkpoint.c.id == session_summaries.c.last_run_id)
        .join(
            _candidate,
            literal_column("candidate.rowid", Integer) == _latest_pending_row,
        )
    )
    .where(sessions.c.deleting == 0)
)


class SqliteSessionSummaryRepository(SessionSummaryRepository):
    def __init__(
        self,
        db: SqliteDatabase,
        *,
        on_summary_committed: Callable[[SessionId], None] | None = None,
    ) -> None:
        self._db = db
        self._on_summary_committed = on_summary_committed

    def _notify_summary_after_commit(self, session_id: SessionId) -> None:
        notify = self._on_summary_committed
        if notify is not None:
            self._db.after_commit(lambda: notify(session_id))

    async def update_title(self, session_id: SessionId, title: str) -> None:
        statement = insert(session_summaries).from_select(
            ["session_id", "title", "content"],
            select(sessions.c.id, literal(title), literal("")).where(
                sessions.c.id == session_id.value, sessions.c.deleting == 0
            ),
        )
        async with self._db.write_connection() as connection:
            result = await connection.execute(
                statement.on_conflict_do_update(
                    index_elements=[session_summaries.c.session_id],
                    set_={"title": statement.excluded.title},
                    where=session_summaries.c.title.is_distinct_from(
                        statement.excluded.title
                    ),
                )
            )
            if result.rowcount > 0:
                self._notify_summary_after_commit(session_id)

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

    async def pending_run(self, session_id: SessionId) -> RunId | None:
        async with self._db.connection() as connection:
            result = await connection.execute(
                _PENDING_RUNS.where(sessions.c.id == session_id.value)
            )
            row = result.mappings().one_or_none()
        return RunId(row["run_id"]) if row is not None else None

    async def pending_sessions(self) -> dict[SessionId, RunId]:
        async with self._db.connection() as connection:
            result = await connection.execute(_PENDING_RUNS)
            return {
                SessionId(row["session_id"]): RunId(row["run_id"])
                for row in result.mappings()
            }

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
            result = await connection.execute(
                statement.on_conflict_do_update(
                    index_elements=[session_summaries.c.session_id],
                    set_={
                        "last_run_id": statement.excluded.last_run_id,
                        "content": statement.excluded.content,
                    },
                )
            )
            if result.rowcount > 0:
                self._notify_summary_after_commit(session_id)

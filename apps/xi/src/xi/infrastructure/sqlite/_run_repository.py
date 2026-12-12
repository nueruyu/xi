from weakref import WeakKeyDictionary

from sqlalchemy import func, select, text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql import ColumnElement
from xi_db import instructions, run_follow_ups, runs, sessions

from ...domain.run import Run, RunId, RunRepository
from ...domain.session import SessionId
from ._database import SqliteDatabase
from ._queries import follow_up_rowid, run_details, run_inputs, run_rowid
from ._rows import input_from_row, run_from_row


_FINISHED_STATUSES = ("completed", "failed", "stopped", "interrupted")


def _run_position(session_id: SessionId, run_id: RunId) -> ColumnElement[int]:
    return (
        select(run_rowid)
        .select_from(runs)
        .where(runs.c.session_id == session_id.value, runs.c.id == run_id.value)
        .correlate(None)
        .scalar_subquery()
    )


class SqliteRunRepository(RunRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db
        # Each write transaction owns a fresh connection. Never compare across transactions.
        self._originals: WeakKeyDictionary[AsyncConnection, dict[RunId, Run]] = (
            WeakKeyDictionary()
        )

    async def add(self, run: Run) -> None:
        initial = run.initial_instruction
        async with self._db.write_connection() as connection:
            await connection.execute(
                instructions.insert().values(
                    id=initial.id.value,
                    session_id=run.session_id.value,
                    prompt=initial.prompt,
                    created_at=initial.created_at,
                )
            )
            await connection.execute(
                runs.insert().values(
                    id=run.id.value,
                    session_id=run.session_id.value,
                    initial_instruction_id=initial.id.value,
                    model_profile=run.model_profile.value,
                    status=run.status,
                    created_at=run.created_at,
                    summary_title=run.summary.title
                    if run.summary is not None
                    else None,
                    summary=run.summary.content if run.summary is not None else None,
                )
            )

    async def save(self, run: Run) -> None:
        async with self._db.write_connection() as connection:
            originals = self._originals.setdefault(connection, {})
            previous = originals.get(run.id)
            if previous is None:
                previous = await self.get(run.id)
            if previous is None:
                return
            await self._save_changes(connection, run, previous)
            originals[run.id] = run

    async def _save_changes(
        self, connection: AsyncConnection, run: Run, previous: Run
    ) -> None:
        if (run.status, run.outcome_text) != (
            previous.status,
            previous.outcome_text,
        ):
            await connection.execute(
                runs.update()
                .where(runs.c.id == run.id.value)
                .values(
                    status=run.status,
                    outcome_text=run.outcome_text,
                )
            )
        if run.summary != previous.summary:
            await connection.execute(
                runs.update()
                .where(runs.c.id == run.id.value)
                .values(
                    summary_title=run.summary.title
                    if run.summary is not None
                    else None,
                    summary=run.summary.content if run.summary is not None else None,
                )
            )
        if not run.live_inputs or previous.live_inputs is run.live_inputs:
            return
        await connection.execute(
            insert(instructions).on_conflict_do_nothing(
                index_elements=[instructions.c.id]
            ),
            [
                {
                    "id": entry.instruction.id.value,
                    "session_id": run.session_id.value,
                    "prompt": entry.instruction.prompt,
                    "created_at": entry.instruction.created_at,
                }
                for entry in run.live_inputs
            ],
        )
        follow_up = insert(run_follow_ups)
        await connection.execute(
            follow_up.on_conflict_do_update(
                index_elements=[run_follow_ups.c.instruction_id],
                set_={"delivered": follow_up.excluded.delivered},
                where=(run_follow_ups.c.run_id == follow_up.excluded.run_id)
                & (run_follow_ups.c.delivered == 0)
                & (follow_up.excluded.delivered == 1),
            ),
            [
                {
                    "run_id": run.id.value,
                    "instruction_id": entry.instruction.id.value,
                    "delivered": entry.delivered,
                }
                for entry in run.live_inputs
            ],
        )

    async def get(self, run_id: RunId) -> Run | None:
        return await self._find(runs.c.id == run_id.value)

    async def get_in_session(self, session_id: SessionId, run_id: RunId) -> Run | None:
        return await self._find(
            runs.c.session_id == session_id.value, runs.c.id == run_id.value
        )

    async def _find(self, *conditions: ColumnElement[bool]) -> Run | None:
        async with self._db.connection() as connection:
            if not connection.in_transaction():
                await connection.exec_driver_sql("BEGIN")
            row = (
                (await connection.execute(run_details.where(*conditions)))
                .mappings()
                .first()
            )
            if row is None:
                return None
            inputs = await connection.execute(
                run_inputs.where(run_follow_ups.c.run_id == row["id"]).order_by(
                    follow_up_rowid
                )
            )
            run = run_from_row(
                row, tuple(input_from_row(item) for item in inputs.mappings())
            )
            self._originals.setdefault(connection, {})[run.id] = run
            return run

    async def has_queued(self, session_id: SessionId) -> bool:
        async with self._db.connection() as connection:
            return (
                await connection.scalar(
                    select(1)
                    .select_from(runs)
                    .where(
                        runs.c.session_id == session_id.value, runs.c.status == "queued"
                    )
                    .limit(1)
                )
            ) is not None

    async def has_queued_before(self, run: Run) -> bool:
        boundary = (
            select(run_rowid)
            .select_from(runs)
            .where(runs.c.id == run.id.value)
            .correlate(None)
        )
        async with self._db.connection() as connection:
            return (
                await connection.scalar(
                    select(1)
                    .select_from(runs)
                    .where(
                        runs.c.session_id == run.session_id.value,
                        runs.c.status == "queued",
                        run_rowid < boundary.scalar_subquery(),
                    )
                    .limit(1)
                )
            ) is not None

    async def queued(self) -> list[Run]:
        async with self._db.connection() as connection:
            rows = await connection.execute(
                run_details.join_from(
                    runs, sessions, sessions.c.id == runs.c.session_id
                )
                .where(runs.c.status == "queued", sessions.c.deleting == 0)
                .order_by(run_rowid)
            )
            return [run_from_row(row) for row in rows.mappings()]

    async def previous_finished_run_id(self, run: Run) -> RunId | None:
        async with self._db.connection() as connection:
            previous = (
                await connection.execute(
                    select(runs.c.id, runs.c.status)
                    .where(
                        runs.c.session_id == run.session_id.value,
                        run_rowid < _run_position(run.session_id, run.id),
                        runs.c.status != "cancelled",
                    )
                    .order_by(run_rowid.desc())
                    .limit(1)
                )
            ).first()
        if previous is None or previous.status not in _FINISHED_STATUSES:
            return None
        return RunId(previous.id)

    async def recent_finished_run_ids(
        self,
        session_id: SessionId,
        through_run_id: RunId,
        *,
        after_run_id: RunId | None,
        limit: int,
    ) -> list[RunId]:
        statement = select(runs.c.id).where(
            runs.c.session_id == session_id.value,
            runs.c.status.in_(_FINISHED_STATUSES),
            run_rowid <= _run_position(session_id, through_run_id),
        )
        if after_run_id is not None:
            statement = statement.where(
                run_rowid > func.coalesce(_run_position(session_id, after_run_id), 0)
            )
        async with self._db.connection() as connection:
            ids = await connection.scalars(
                statement.order_by(run_rowid.desc()).limit(limit)
            )
            return [RunId(value) for value in reversed(ids.all())]

    async def executing(self) -> list[RunId]:
        async with self._db.connection() as connection:
            # Match the SQLite partial index predicate exactly; bound values
            # prevent the planner from using one_executing_run_per_session.
            ids = await connection.scalars(
                select(runs.c.id).where(text("status IN ('running', 'stopping')"))
            )
            return [RunId(id_) for id_ in ids]

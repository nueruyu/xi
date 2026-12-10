import json
from weakref import WeakKeyDictionary

from sqlalchemy.ext.asyncio import AsyncConnection

from ...domain.run import Run, RunId, RunRepository
from ...domain.session import SessionId
from ._database import SqliteDatabase
from ._rows import fetch_rows, input_from_row, run_details, run_from_row, run_inputs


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
            await connection.exec_driver_sql(
                """INSERT INTO instructions (id, session_id, prompt, created_at)
                   VALUES (?, ?, ?, ?)""",
                (
                    initial.id.value,
                    run.session_id.value,
                    initial.prompt,
                    initial.created_at,
                ),
            )
            await connection.exec_driver_sql(
                """INSERT INTO runs (id, session_id, initial_instruction_id, status, created_at, summary_title, summary)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    run.id.value,
                    run.session_id.value,
                    initial.id.value,
                    run.status,
                    run.created_at,
                    run.summary.title if run.summary is not None else None,
                    run.summary.content if run.summary is not None else None,
                ),
            )

    async def save(self, run: Run) -> None:
        async with self._db.write_connection() as connection:
            originals = self._originals.setdefault(connection, {})
            await self._save_changes(connection, run, originals.get(run.id))
            originals[run.id] = run

    async def _save_changes(
        self, connection: AsyncConnection, run: Run, previous: Run | None
    ) -> None:
        if previous is None or (run.status, run.outcome_text, run.final_output_ids) != (
            previous.status,
            previous.outcome_text,
            previous.final_output_ids,
        ):
            await connection.exec_driver_sql(
                "UPDATE runs SET status = ?, outcome_text = ?, final_output_ids = ? WHERE id = ?",
                (
                    run.status,
                    run.outcome_text,
                    json.dumps([item.value for item in run.final_output_ids])
                    if run.final_output_ids is not None
                    else None,
                    run.id.value,
                ),
            )
        if previous is None or run.summary != previous.summary:
            await connection.exec_driver_sql(
                "UPDATE runs SET summary_title = ?, summary = ? WHERE id = ?",
                (
                    run.summary.title if run.summary is not None else None,
                    run.summary.content if run.summary is not None else None,
                    run.id.value,
                ),
            )
        if not run.live_inputs or (
            previous is not None and previous.live_inputs is run.live_inputs
        ):
            return
        await connection.exec_driver_sql(
            """INSERT INTO instructions (id, session_id, prompt, created_at)
               VALUES (?, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
            [
                (
                    entry.instruction.id.value,
                    run.session_id.value,
                    entry.instruction.prompt,
                    entry.instruction.created_at,
                )
                for entry in run.live_inputs
            ],
        )
        await connection.exec_driver_sql(
            """INSERT INTO run_follow_ups (run_id, instruction_id, delivered) VALUES (?, ?, ?)
               ON CONFLICT(instruction_id) DO UPDATE SET delivered = excluded.delivered
               WHERE run_follow_ups.run_id = excluded.run_id
                 AND run_follow_ups.delivered = 0 AND excluded.delivered = 1""",
            [
                (run.id.value, entry.instruction.id.value, entry.delivered)
                for entry in run.live_inputs
            ],
        )

    async def get(self, run_id: RunId) -> Run | None:
        return await self._find("r.id = ?", (run_id.value,))

    async def get_in_session(self, session_id: SessionId, run_id: RunId) -> Run | None:
        return await self._find(
            "r.session_id = ? AND r.id = ?", (session_id.value, run_id.value)
        )

    async def _find(self, condition: str, parameters: tuple[str, ...]) -> Run | None:
        async with self._db.connection() as connection:
            if not connection.in_transaction():
                await connection.exec_driver_sql("BEGIN")
            rows = await fetch_rows(
                connection, run_details + " WHERE " + condition, parameters
            )
            row = next(iter(rows), None)
            if row is None:
                return None
            inputs = await fetch_rows(
                connection,
                run_inputs + " WHERE f.run_id = ? ORDER BY f.rowid",
                (row["id"],),
            )
            run = run_from_row(
                row,
                tuple(input_from_row(item) for item in inputs),
            )
            self._originals.setdefault(connection, {})[run.id] = run
            return run

    async def has_queued(self, session_id: SessionId) -> bool:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                "SELECT 1 FROM runs WHERE session_id = ? AND status = 'queued' LIMIT 1",
                (session_id.value,),
            )
            return bool(rows)

    async def has_queued_before(self, run: Run) -> bool:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                """SELECT 1 FROM runs WHERE session_id = ? AND status = 'queued'
                   AND rowid < (SELECT rowid FROM runs WHERE id = ?) LIMIT 1""",
                (run.session_id.value, run.id.value),
            )
            return bool(rows)

    async def queued(self) -> list[Run]:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                run_details
                + """
                JOIN sessions AS s ON s.id = r.session_id
                WHERE r.status = 'queued' AND s.deleting = 0
                ORDER BY r.rowid""",
            )
            return [run_from_row(row) for row in rows]

    async def unsummarized(self) -> list[Run]:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                run_details
                + """ JOIN sessions AS s ON s.id = r.session_id
                WHERE r.status IN ('completed', 'failed', 'stopped', 'interrupted')
                  AND (r.summary IS NULL OR r.summary_title IS NULL)
                  AND s.deleting = 0 ORDER BY r.rowid""",
            )
            return [run for row in rows if (run := run_from_row(row)).needs_summary]

    async def executing(self) -> list[RunId]:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                "SELECT id FROM runs WHERE status IN ('running', 'stopping')",
            )
            return [RunId(row["id"]) for row in rows]

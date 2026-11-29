import json
from weakref import WeakKeyDictionary

from aiosqlite import Connection, Row

from ...domain.exceptions import ConflictError
from ...domain.run import (
    Run,
    RunId,
    RunRepository,
    ToolAccess,
    ToolExecution,
    ToolExecutionId,
)
from ...domain.session import SessionId
from ._database import SqliteDatabase
from ._rows import input_from_row, run_details, run_from_row, run_inputs


def _tool_from_row(row: Row) -> ToolExecution:
    return ToolExecution(
        ToolExecutionId(RunId(row["run_id"]), row["call_id"]),
        row["name"],
        row["state"],
        ToolAccess(row["access"]),
        json.loads(row["preview"]) if row["preview"] is not None else None,
    )


class SqliteRuns(RunRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db
        # Each write transaction owns a fresh connection. Never compare across transactions.
        self._originals: WeakKeyDictionary[Connection, dict[RunId, Run]] = (
            WeakKeyDictionary()
        )

    async def add(self, run: Run) -> None:
        initial = run.initial_instruction
        async with self._db.write_connection() as connection:
            await connection.execute(
                """INSERT INTO instructions (id, session_id, prompt, created_at)
                   VALUES (?, ?, ?, ?)""",
                (
                    initial.id.value,
                    run.session_id.value,
                    initial.prompt,
                    initial.created_at,
                ),
            )
            await connection.execute(
                """INSERT INTO runs (id, session_id, initial_instruction_id, status, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    run.id.value,
                    run.session_id.value,
                    initial.id.value,
                    run.status,
                    run.created_at,
                ),
            )

            await self._save_tools(connection, run, None)

    @staticmethod
    async def _save_tools(
        connection: Connection, run: Run, previous: Run | None
    ) -> None:
        if not run.tools or (previous is not None and previous.tools is run.tools):
            return
        originals = {tool.id: tool for tool in previous.tools} if previous else {}
        changed = [
            (position, tool)
            for position, tool in enumerate(run.tools)
            if originals.get(tool.id) != tool
        ]
        if changed:
            await connection.executemany(
                """INSERT INTO run_tool_executions (run_id,call_id,name,access,state,preview,position)
                   VALUES (?,?,?,?,?,?,?) ON CONFLICT(run_id,call_id) DO UPDATE
                   SET state=excluded.state,
                       preview=CASE WHEN excluded.state = 'running' THEN preview ELSE NULL END
                   WHERE (state = 'queued' OR (state = 'running' AND excluded.state != 'queued'))
                     AND state != excluded.state""",
                [
                    (
                        run.id.value,
                        t.id.call_id,
                        t.name,
                        t.access,
                        t.state,
                        json.dumps(t.preview) if t.preview is not None else None,
                        position,
                    )
                    for position, t in changed
                ],
            )

    async def save(self, run: Run) -> None:
        async with self._db.write_connection() as connection:
            originals = self._originals.setdefault(connection, {})
            await self._save_changes(connection, run, originals.get(run.id))
            originals[run.id] = run

    async def _save_changes(
        self, connection: Connection, run: Run, previous: Run | None
    ) -> None:
        await self._save_tools(connection, run, previous)
        if previous is None or (run.status, run.outcome_text) != (
            previous.status,
            previous.outcome_text,
        ):
            await connection.execute(
                "UPDATE runs SET status = ?, outcome_text = ? WHERE id = ?",
                (run.status, run.outcome_text, run.id.value),
            )
        if not run.live_inputs or (
            previous is not None and previous.live_inputs is run.live_inputs
        ):
            return
        await connection.executemany(
            """INSERT INTO instructions (id, session_id, prompt, created_at)
               VALUES (?, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
            (
                (
                    entry.instruction.id.value,
                    run.session_id.value,
                    entry.instruction.prompt,
                    entry.instruction.created_at,
                )
                for entry in run.live_inputs
            ),
        )
        await connection.executemany(
            """INSERT INTO run_follow_ups (run_id, instruction_id, delivered) VALUES (?, ?, ?)
               ON CONFLICT(instruction_id) DO UPDATE SET delivered = excluded.delivered
               WHERE run_follow_ups.run_id = excluded.run_id
                 AND run_follow_ups.delivered = 0 AND excluded.delivered = 1""",
            (
                (run.id.value, entry.instruction.id.value, entry.delivered)
                for entry in run.live_inputs
            ),
        )

    async def get(self, run_id: RunId) -> Run | None:
        return await self._find("r.id = ?", (run_id.value,))

    async def get_in_session(self, session_id: SessionId, run_id: RunId) -> Run | None:
        return await self._find(
            "r.session_id = ? AND r.id = ?", (session_id.value, run_id.value)
        )

    async def _find(self, condition: str, parameters: tuple[str, ...]) -> Run | None:
        async with self._db.connection() as connection:
            if not connection.in_transaction:
                await connection.execute("BEGIN")
            rows = await connection.execute_fetchall(
                run_details + " WHERE " + condition, parameters
            )
            row = next(iter(rows), None)
            if row is None:
                return None
            inputs = await connection.execute_fetchall(
                run_inputs + " WHERE f.run_id = ? ORDER BY f.rowid",
                (row["id"],),
            )
            tools = await connection.execute_fetchall(
                "SELECT * FROM run_tool_executions WHERE run_id = ? ORDER BY position",
                (row["id"],),
            )
            run = run_from_row(
                row,
                tuple(input_from_row(item) for item in inputs),
                tuple(_tool_from_row(t) for t in tools),
            )
            self._originals.setdefault(connection, {})[run.id] = run
            return run

    async def get_tool(self, id: ToolExecutionId) -> ToolExecution:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                "SELECT * FROM run_tool_executions WHERE run_id = ? AND call_id = ?",
                (id.run_id.value, id.call_id),
            )
        row = next(iter(rows), None)
        if row is None:
            raise ConflictError("Unknown tool execution ID in this run.")
        return _tool_from_row(row)

    async def save_tool_progress(
        self, id: ToolExecutionId, preview: dict[str, str]
    ) -> None:
        async with self._db.write_connection() as connection:
            cursor = await connection.execute(
                "UPDATE run_tool_executions SET preview = ? WHERE run_id = ? AND call_id = ? AND state = 'running'",
                (json.dumps(preview), id.run_id.value, id.call_id),
            )
            if cursor.rowcount != 1:
                raise ConflictError("Only a running tool can report progress.")

    async def has_queued(self, session_id: SessionId) -> bool:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                "SELECT 1 FROM runs WHERE session_id = ? AND status = 'queued' LIMIT 1",
                (session_id.value,),
            )
            return bool(rows)

    async def next_queued(self) -> Run | None:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                run_details
                + """
                JOIN sessions AS s ON s.id = r.session_id
                WHERE r.status = 'queued' AND s.active_run_id IS NULL AND s.deleting = 0
                ORDER BY r.rowid LIMIT 1""",
            )
            row = next(iter(rows), None)
            return None if row is None else run_from_row(row)

    async def previous(self, run: Run) -> list[RunId]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                """SELECT id FROM runs WHERE session_id = ?
                   AND rowid < (SELECT rowid FROM runs WHERE id = ?)
                   ORDER BY rowid DESC""",
                (run.session_id.value, run.id.value),
            )
            return [RunId(row["id"]) for row in rows]

    async def executing(self) -> list[RunId]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                "SELECT id FROM runs WHERE status IN ('running', 'stopping')"
            )
            return [RunId(row["id"]) for row in rows]

    async def stop_requested(self) -> list[RunId]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                "SELECT id FROM runs WHERE status = 'stopping'"
            )
            return [RunId(row["id"]) for row in rows]

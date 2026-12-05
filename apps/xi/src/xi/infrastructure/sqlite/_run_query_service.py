import json
from collections.abc import Collection
from typing import cast

from aiosqlite import Connection

from ...application.run import (
    InstructionDeliveryView,
    RecordedToolCall,
    RunContextSource,
    RunQueryService,
    RunSummaryView,
    RunView,
    SessionRunPage,
    SessionUsage,
)
from ...domain.run import (
    SUMMARIZABLE_RUN_STATUSES,
    Instruction,
    InstructionId,
    RunId,
    RunStatus,
)
from ...domain.session import SessionId
from ...domain.tool_execution import ToolExecutionId
from ._database import SqliteDatabase
from ._observations import usage_json
from ._rows import instruction_from_row, session_exists


async def read_run_views(
    connection: Connection,
    params: tuple[str],
    run_id: str | None = None,
    *,
    after: int | None = None,
    previews: bool = False,
    instruction_window: int | None = None,
    run_ids: tuple[str, ...] | None = None,
    defer_long_instructions: bool = False,
) -> tuple[RunView, ...]:
    values: tuple[str | int, ...] = params
    predicate = ""
    if run_id is not None:
        predicate = " = ?"
        values += (run_id,)
    elif after is not None:
        predicate = """ IN (SELECT e.run_id FROM run_events e JOIN runs changed ON changed.id = e.run_id
                             WHERE changed.session_id = ? AND e.id > ?)"""
        values += (*params, after)
    elif run_ids is not None:
        predicate = " IN (SELECT value FROM json_each(?))"
        values += (json.dumps(run_ids),)
    columns = "i.prompt AS prompt, NULL AS prompt_ref"
    join_run = ""
    if defer_long_instructions:
        deferred = "length(CAST(i.prompt AS BLOB)) > 1024"
        columns = f"CASE WHEN {deferred} THEN substr(i.prompt,1,160) ELSE i.prompt END AS prompt, CASE WHEN {deferred} THEN i.id END AS prompt_ref"
    elif instruction_window is not None:
        cutoff = await connection.execute_fetchall(
            "SELECT rowid FROM runs WHERE session_id = ? ORDER BY rowid DESC LIMIT 1 OFFSET ?",
            (*params, instruction_window),
        )
        old = next(iter(cutoff), None)
        if old is not None:
            deferred = "r.rowid <= ? AND r.status = 'completed' AND length(CAST(i.prompt AS BLOB)) > 1024"
            columns = f"CASE WHEN {deferred} THEN substr(i.prompt,1,160) ELSE i.prompt END AS prompt, CASE WHEN {deferred} THEN i.id END AS prompt_ref"
            values = (int(old[0]), int(old[0]), *values)
            join_run = " JOIN runs r ON r.id = f.run_id"
    by_run: dict[RunId, list[InstructionDeliveryView]] = {}
    if not previews:
        inputs = await connection.execute_fetchall(
            f"""SELECT f.run_id, i.id, {columns}, f.delivered
               FROM run_follow_ups AS f JOIN instructions AS i ON i.id = f.instruction_id"""
            + join_run
            + " WHERE i.session_id = ?"
            + (" AND f.run_id" + predicate if predicate else "")
            + " ORDER BY f.rowid",
            values,
        )
        for row in inputs:
            by_run.setdefault(RunId(row["run_id"]), []).append(
                InstructionDeliveryView(
                    InstructionId(row["id"]),
                    row["prompt"],
                    bool(row["delivered"]),
                    InstructionId(row["prompt_ref"]) if row["prompt_ref"] else None,
                )
            )
    async with connection.execute(
        f"""SELECT r.id, {columns}, r.status, r.created_at, u.summary
           FROM runs AS r JOIN instructions AS i ON i.id = r.initial_instruction_id
           LEFT JOIN run_usage u ON u.run_id=r.id
           WHERE r.session_id = ?"""
        + (" AND r.id" + predicate if predicate else "")
        + " ORDER BY r.rowid",
        values,
    ) as cursor:
        runs = [
            RunView(
                RunId(row["id"]),
                " ".join(row["prompt"].split())[:160] if previews else row["prompt"],
                cast(RunStatus, row["status"]),
                row["created_at"],
                tuple(by_run.get(RunId(row["id"]), [])),
                InstructionId(row["prompt_ref"]) if row["prompt_ref"] else None,
                usage_json.validate_json(row["summary"]) if row["summary"] else None,
            )
            async for row in cursor
        ]
    return tuple(runs)


async def read_session_usage(
    connection: Connection, session_id: str
) -> SessionUsage | None:
    rows = await connection.execute_fetchall(
        "SELECT r.status, u.summary FROM runs r LEFT JOIN run_usage u ON u.run_id = r.id WHERE r.session_id = ? ORDER BY r.rowid",
        (session_id,),
    )
    return SessionUsage.from_runs(
        (
            cast(RunStatus, row["status"]),
            usage_json.validate_json(row["summary"]) if row["summary"] else None,
        )
        for row in rows
    )


class SqliteRunQueryService(RunQueryService):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def is_running(self, run_id: RunId) -> bool:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                "SELECT 1 FROM runs WHERE id = ? AND status = 'running'",
                (run_id.value,),
            )
            return bool(rows)

    async def tool_calls(
        self,
        run_id: RunId,
        execution_ids: Collection[ToolExecutionId] | None = None,
        call_id: str | None = None,
    ) -> list[RecordedToolCall]:
        selection = ""
        values: list[str] = []
        if execution_ids is not None:
            if not execution_ids:
                return []
            selection += (
                " AND launch.tool_execution_id IN (SELECT value FROM json_each(?))"
            )
            values.append(
                json.dumps([execution_id.value for execution_id in execution_ids])
            )
        if call_id is not None:
            selection += " AND launch.tool_call_id = ?"
            values.append(call_id)
        return await self._tool_calls(
            run_id, selection, values, by_execution_id=execution_ids is not None
        )

    async def unfinished_tool_calls(self, run_id: RunId) -> list[RecordedToolCall]:
        return await self._tool_calls(
            run_id,
            """ AND NOT EXISTS (
                SELECT 1 FROM run_events outcome
                WHERE outcome.run_id = launch.run_id AND outcome.tool_call_id = launch.tool_call_id
                  AND outcome.kind IN ('tool_result','tool_error','tool_cancelled','tool_interrupted')
            )""",
            [],
        )

    async def _tool_calls(
        self,
        run_id: RunId,
        selection: str,
        values: list[str],
        *,
        by_execution_id: bool = False,
    ) -> list[RecordedToolCall]:
        # Ordering by cursor would otherwise favor scanning every event in the run.
        index = "tool_launch_by_execution" if by_execution_id else "tool_launch_by_call"
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                f"""SELECT launch.tool_call_id, launch.text, launch.tool_execution_id
                   FROM run_events launch INDEXED BY {index}
                   WHERE launch.run_id = ? AND launch.tool_execution_id IS NOT NULL"""
                + selection
                + " ORDER BY launch.id",
                (run_id.value, *values),
            )
        return [
            RecordedToolCall(
                row["tool_call_id"],
                row["text"],
                ToolExecutionId(row["tool_execution_id"]),
            )
            for row in rows
        ]

    async def pending_instructions(self, run_id: RunId) -> list[Instruction] | None:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                """SELECT i.id AS instruction_id, i.prompt, i.created_at AS instruction_created_at
                   FROM runs r LEFT JOIN run_follow_ups f
                     ON f.run_id = r.id AND f.delivered = 0 AND r.status = 'running'
                   LEFT JOIN instructions i ON i.id = f.instruction_id
                   WHERE r.id = ? ORDER BY f.rowid""",
                (run_id.value,),
            )
            if not rows:
                return None
            return [
                instruction_from_row(row)
                for row in rows
                if row["instruction_id"] is not None
            ]

    async def previous_context(
        self, session_id: SessionId, run_id: RunId
    ) -> tuple[RunContextSource, ...]:
        placeholders = ", ".join("?" for _ in SUMMARIZABLE_RUN_STATUSES)
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                f"""SELECT id, status, summary_title, summary FROM runs
                   WHERE session_id = ? AND status IN ({placeholders})
                     AND rowid < (SELECT rowid FROM runs WHERE id = ? AND session_id = ?)
                   ORDER BY rowid""",
                (
                    session_id.value,
                    *SUMMARIZABLE_RUN_STATUSES,
                    run_id.value,
                    session_id.value,
                ),
            )
            return tuple(
                RunContextSource(
                    RunId(row["id"]),
                    cast(RunStatus, row["status"]),
                    RunSummaryView(row["summary_title"], row["summary"])
                    if row["summary_title"] is not None and row["summary"] is not None
                    else None,
                )
                for row in rows
            )

    async def runs(
        self, session_id: SessionId, after: int | None = None
    ) -> SessionRunPage | None:
        params = (session_id.value,)
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            if not await session_exists(connection, session_id):
                return None
            runs = await read_run_views(connection, params, after=after)
            if after is None:
                usage = SessionUsage.from_runs((run.status, run.usage) for run in runs)
            else:
                # A delta carries totals for the whole session, without loading older instructions.
                usage = await read_session_usage(connection, session_id.value)
            return SessionRunPage(runs, usage)

    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None:
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            runs = await read_run_views(connection, (session_id.value,), run_id.value)
            return next(iter(runs), None)

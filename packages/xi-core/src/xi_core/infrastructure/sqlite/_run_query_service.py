import json
from collections.abc import Sequence
from typing import cast

from aiosqlite import Connection

from ...application.run import (
    InstructionDeliveryView,
    RunQueryService,
    RunView,
    SessionRunPage,
    SessionUsage,
    ToolExecutionView,
)
from ...domain.run import (
    PENDING_TOOL_STATES,
    Instruction,
    InstructionId,
    RunId,
    RunStatus,
    ToolExecutionId,
)
from ...domain.session import SessionId
from ._database import SqliteDatabase
from ._observations import preview_json, usage_json
from ._rows import instruction_from_row, session_exists


async def read_run_views(
    connection: Connection,
    params: tuple[str],
    run_id: str | None = None,
    *,
    after: int | None = None,
    previews: bool = False,
    instruction_window: int | None = None,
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
    columns = "i.prompt AS prompt, NULL AS prompt_ref"
    join_run = ""
    if instruction_window is not None:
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


class SqliteRunQueryService(RunQueryService):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def tool_executions(
        self, run_id: RunId, call_ids: Sequence[str] | None
    ) -> list[ToolExecutionView]:
        if call_ids is None:
            selection, values = "t.state", PENDING_TOOL_STATES
        elif call_ids:
            selection, values = "t.call_id", call_ids
        else:
            return []
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                """SELECT t.call_id, t.name, t.state, e.detail FROM run_tool_executions t
                   LEFT JOIN run_events e ON t.state='running' AND e.kind='tool_progress'
                     AND e.run_id=t.run_id AND e.tool_call_id=t.call_id
                   WHERE t.run_id=? AND """
                + selection
                + " IN (SELECT value FROM json_each(?)) ORDER BY t.position",
                (run_id.value, json.dumps(list(values))),
            )
        return [
            ToolExecutionView(
                ToolExecutionId(run_id, row["call_id"]),
                row["name"],
                row["state"],
                preview_json.validate_json(row["detail"])
                if row["detail"] is not None
                else None,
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
                rows = await connection.execute_fetchall(
                    "SELECT r.status, u.summary FROM runs r LEFT JOIN run_usage u ON u.run_id = r.id WHERE r.session_id = ?",
                    params,
                )
                usage = SessionUsage.from_runs(
                    (
                        cast(RunStatus, row["status"]),
                        usage_json.validate_json(row["summary"])
                        if row["summary"]
                        else None,
                    )
                    for row in rows
                )
            return SessionRunPage(runs, usage)

    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None:
        async with self._db.connection() as connection:
            await connection.execute("BEGIN")
            runs = await read_run_views(connection, (session_id.value,), run_id.value)
            return next(iter(runs), None)

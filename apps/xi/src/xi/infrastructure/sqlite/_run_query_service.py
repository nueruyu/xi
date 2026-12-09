import json
from collections.abc import Collection
from typing import cast

from pydantic import TypeAdapter
from sqlalchemy import text
from sqlalchemy.engine import RowMapping as Row
from sqlalchemy.ext.asyncio import AsyncConnection

from ...application.run import (
    AgentMetrics,
    InferenceUsageRecord,
    InstructionDeliveryView,
    RunQueryService,
    RunView,
    SessionRunPage,
    SessionUsage,
    UsageBreakdown,
)
from ...domain.run import (
    Instruction,
    InstructionId,
    RunId,
    RunStatus,
)
from ...domain.session import SessionId
from ...domain.tool_execution import ToolCallReference, ToolExecutionId
from ._database import SqliteDatabase
from ._observations import metrics_json
from ._rows import fetch_rows, instruction_from_row, session_exists

_inference_usage_json = TypeAdapter(list[InferenceUsageRecord])
_USAGE_COLUMNS = """(
    SELECT json_group_array(json_object(
        'inference_id', u.inference_id, 'purpose', u.purpose, 'usage', json(u.summary)
    )) FROM (
        SELECT inference_id, purpose, summary FROM inference_usage
        WHERE run_id = r.id ORDER BY rowid
    ) u
) AS inference_usage,
    (SELECT metrics FROM run_metrics WHERE run_id = r.id) AS agent_metrics"""


def _read_usage(row: Row) -> UsageBreakdown | None:
    items = _inference_usage_json.validate_json(row["inference_usage"])
    return UsageBreakdown.for_run(items, cast(RunStatus, row["status"]))


def _read_metrics(row: Row) -> AgentMetrics | None:
    data = row["agent_metrics"]
    return metrics_json.validate_json(data) if data is not None else None


async def read_run_views(
    connection: AsyncConnection,
    params: tuple[str],
    run_id: str | None = None,
    *,
    after: int | None = None,
    previews: bool = False,
    instruction_window: int | None = None,
    run_ids: tuple[str, ...] | None = None,
    defer_long_instructions: bool = False,
) -> tuple[RunView, ...]:
    values: dict[str, str | int] = {"session": params[0]}
    predicate = ""
    if run_id is not None:
        predicate = " = :run"
        values["run"] = run_id
    elif after is not None:
        predicate = """ IN (SELECT e.run_id FROM run_events e JOIN runs changed ON changed.id = e.run_id
                             WHERE changed.session_id = :session AND e.id > :after)"""
        values["after"] = after
    elif run_ids is not None:
        predicate = " IN (SELECT value FROM json_each(:runs))"
        values["runs"] = json.dumps(run_ids)
    columns = "i.prompt AS prompt, NULL AS prompt_ref"
    join_run = ""
    if defer_long_instructions:
        deferred = "length(CAST(i.prompt AS BLOB)) > 1024"
        columns = f"CASE WHEN {deferred} THEN substr(i.prompt,1,160) ELSE i.prompt END AS prompt, CASE WHEN {deferred} THEN i.id END AS prompt_ref"
    elif instruction_window is not None:
        cutoff = await fetch_rows(
            connection,
            "SELECT rowid FROM runs WHERE session_id = ? ORDER BY rowid DESC LIMIT 1 OFFSET ?",
            (*params, instruction_window),
        )
        old = next(iter(cutoff), None)
        if old is not None:
            deferred = "r.rowid <= :cutoff AND r.status = 'completed' AND length(CAST(i.prompt AS BLOB)) > 1024"
            columns = f"CASE WHEN {deferred} THEN substr(i.prompt,1,160) ELSE i.prompt END AS prompt, CASE WHEN {deferred} THEN i.id END AS prompt_ref"
            values["cutoff"] = int(old["rowid"])
            join_run = " JOIN runs r ON r.id = f.run_id"
    by_run: dict[RunId, list[InstructionDeliveryView]] = {}
    if not previews:
        inputs = await fetch_rows(
            connection,
            f"""SELECT f.run_id, i.id, {columns}, f.delivered
               FROM run_follow_ups AS f JOIN instructions AS i ON i.id = f.instruction_id"""
            + join_run
            + " WHERE i.session_id = :session"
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
    statement = text(
        f"""SELECT r.id, {columns}, r.status, r.created_at, {_USAGE_COLUMNS}
           FROM runs AS r JOIN instructions AS i ON i.id = r.initial_instruction_id
           WHERE r.session_id = :session"""
        + (" AND r.id" + predicate if predicate else "")
        + " ORDER BY r.rowid"
    )
    async with connection.stream(statement, values) as cursor:
        runs = [
            RunView(
                RunId(row["id"]),
                " ".join(row["prompt"].split())[:160] if previews else row["prompt"],
                cast(RunStatus, row["status"]),
                row["created_at"],
                tuple(by_run.get(RunId(row["id"]), [])),
                InstructionId(row["prompt_ref"]) if row["prompt_ref"] else None,
                _read_usage(row),
                _read_metrics(row),
            )
            async for row in cursor.mappings()
        ]
    return tuple(runs)


async def read_session_usage(
    connection: AsyncConnection, session_id: str
) -> SessionUsage | None:
    rows = await fetch_rows(
        connection,
        f"""SELECT r.status, {_USAGE_COLUMNS} FROM runs r
            WHERE r.session_id = ? ORDER BY r.rowid""",
        (session_id,),
    )
    return SessionUsage.from_runs(
        (
            cast(RunStatus, row["status"]),
            _read_usage(row),
            _read_metrics(row),
        )
        for row in rows
    )


class SqliteRunQueryService(RunQueryService):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def is_running(self, run_id: RunId) -> bool:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                "SELECT 1 FROM runs WHERE id = ? AND status = 'running'",
                (run_id.value,),
            )
            return bool(rows)

    async def tool_calls(
        self,
        run_id: RunId,
        execution_ids: Collection[ToolExecutionId] | None = None,
        call_id: str | None = None,
    ) -> list[ToolCallReference]:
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

    async def unfinished_tool_calls(self, run_id: RunId) -> list[ToolCallReference]:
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
    ) -> list[ToolCallReference]:
        # Ordering by cursor would otherwise favor scanning every event in the run.
        index = "tool_launch_by_execution" if by_execution_id else "tool_launch_by_call"
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
                f"""SELECT launch.tool_call_id, launch.text, launch.tool_execution_id
                   FROM run_events launch INDEXED BY {index}
                   WHERE launch.run_id = ? AND launch.tool_execution_id IS NOT NULL"""
                + selection
                + " ORDER BY launch.id",
                (run_id.value, *values),
            )
        return [
            ToolCallReference(
                row["tool_call_id"],
                row["text"],
                ToolExecutionId(row["tool_execution_id"]),
            )
            for row in rows
        ]

    async def pending_instructions(self, run_id: RunId) -> list[Instruction] | None:
        async with self._db.connection() as connection:
            rows = await fetch_rows(
                connection,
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
            await connection.exec_driver_sql("BEGIN")
            if not await session_exists(connection, session_id):
                return None
            runs = await read_run_views(connection, params, after=after)
            if after is None:
                usage = SessionUsage.from_runs(
                    (run.status, run.usage, run.metrics) for run in runs
                )
            else:
                # A delta carries totals for the whole session, without loading older instructions.
                usage = await read_session_usage(connection, session_id.value)
            return SessionRunPage(runs, usage)

    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            runs = await read_run_views(connection, (session_id.value,), run_id.value)
            return next(iter(runs), None)

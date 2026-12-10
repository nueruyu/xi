import json
from collections.abc import Collection
from dataclasses import replace
from typing import cast

from pydantic import TypeAdapter
from sqlalchemy import LargeBinary, Text, case, func, literal_column, null, select
from sqlalchemy import cast as sql_cast
from sqlalchemy.engine import RowMapping as Row
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.sql import ColumnElement
from xi_db import (
    instructions,
    run_events,
    run_follow_ups,
    run_metrics,
    runs,
)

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
    RunSummary,
)
from ...domain.session import SessionId
from ...domain.tool_execution import ToolCallReference, ToolExecutionId
from ._database import SqliteDatabase
from ._observations import metrics_json
from ._queries import (
    fetch_rows,
    follow_up_rowid,
    instruction_columns,
    run_rowid,
    session_exists,
)
from ._rows import instruction_from_row

_inference_usage_json = TypeAdapter(list[InferenceUsageRecord])
# Keep the ordered SQLite JSON aggregation in SQL for readability.
_USAGE_COLUMNS = (
    literal_column(
        """(
            SELECT json_group_array(json_object(
                'inference_id', u.inference_id, 'purpose', u.purpose,
                'usage', json(u.summary)
            )) FROM (
                SELECT inference_id, purpose, summary FROM inference_usage
                WHERE run_id = runs.id ORDER BY rowid
            ) u
        )""",
        type_=Text(),
    ).label("inference_usage"),
    select(run_metrics.c.metrics)
    .where(run_metrics.c.run_id == runs.c.id)
    .scalar_subquery()
    .label("agent_metrics"),
)
_INSTRUCTION_BODY_BYTES = 1024
_INSTRUCTION_PREVIEW_CHARS = 160


def _read_usage(row: Row) -> UsageBreakdown | None:
    items = _inference_usage_json.validate_json(row["inference_usage"])
    return UsageBreakdown.for_run(items, cast(RunStatus, row["status"]))


def _read_metrics(row: Row) -> AgentMetrics | None:
    data = row["agent_metrics"]
    return metrics_json.validate_json(data) if data is not None else None


async def read_run_views(
    connection: AsyncConnection,
    session_id: str,
    run_id: str | None = None,
    *,
    after: int | None = None,
    previews: bool = False,
    instruction_window: int | None = None,
    run_ids: tuple[str, ...] | None = None,
    defer_long_instructions: bool = False,
) -> tuple[RunView, ...]:
    selection: tuple[ColumnElement[bool], ...] = ()
    input_selection: tuple[ColumnElement[bool], ...] = ()
    if run_id is not None:
        selection = (runs.c.id == run_id,)
        input_selection = (run_follow_ups.c.run_id == run_id,)
    elif after is not None:
        changed = runs.alias("changed")
        changed_runs = (
            select(run_events.c.run_id)
            .join_from(run_events, changed, changed.c.id == run_events.c.run_id)
            .where(changed.c.session_id == session_id, run_events.c.id > after)
        )
        selection = (runs.c.id.in_(changed_runs),)
        input_selection = (run_follow_ups.c.run_id.in_(changed_runs),)
    elif run_ids is not None:
        # Keep the existing single JSON bind and SQLite membership subquery.
        page_runs = select(
            func.json_each(json.dumps(run_ids)).table_valued("value").c.value
        )
        selection = (runs.c.id.in_(page_runs),)
        input_selection = (run_follow_ups.c.run_id.in_(page_runs),)

    prompt = instructions.c.prompt
    columns = (prompt, null().label("prompt_ref"))
    deferred = None
    cutoff = None
    long_instruction = (
        func.length(sql_cast(prompt, LargeBinary)) > _INSTRUCTION_BODY_BYTES
    )
    if defer_long_instructions:
        deferred = long_instruction
    elif instruction_window is not None:
        cutoff = await connection.scalar(
            select(run_rowid)
            .where(runs.c.session_id == session_id)
            .order_by(run_rowid.desc())
            .limit(1)
            .offset(instruction_window)
        )
        if cutoff is not None:
            deferred = (
                (run_rowid <= cutoff)
                & (runs.c.status == "completed")
                & long_instruction
            )
    if deferred is not None:
        columns = (
            case(
                (deferred, func.substr(prompt, 1, _INSTRUCTION_PREVIEW_CHARS)),
                else_=prompt,
            ).label("prompt"),
            case((deferred, instructions.c.id)).label("prompt_ref"),
        )

    by_run: dict[RunId, list[InstructionDeliveryView]] = {}
    if not previews:
        input_statement = (
            select(
                run_follow_ups.c.run_id,
                instructions.c.id,
                *columns,
                run_follow_ups.c.delivered,
            )
            .join_from(
                run_follow_ups,
                instructions,
                instructions.c.id == run_follow_ups.c.instruction_id,
            )
            .where(instructions.c.session_id == session_id, *input_selection)
            .order_by(follow_up_rowid)
        )
        if cutoff is not None:
            input_statement = input_statement.join_from(
                run_follow_ups, runs, runs.c.id == run_follow_ups.c.run_id
            )
        inputs = (await connection.execute(input_statement)).mappings()
        for row in inputs:
            by_run.setdefault(RunId(row["run_id"]), []).append(
                InstructionDeliveryView(
                    InstructionId(row["id"]),
                    row["prompt"],
                    bool(row["delivered"]),
                    InstructionId(row["prompt_ref"]) if row["prompt_ref"] else None,
                )
            )
    statement = (
        select(runs.c.id, *columns, runs.c.status, runs.c.created_at, *_USAGE_COLUMNS)
        .join_from(
            runs, instructions, instructions.c.id == runs.c.initial_instruction_id
        )
        .where(runs.c.session_id == session_id, *selection)
        .order_by(run_rowid)
    )
    async with connection.stream(statement) as cursor:
        views = [
            RunView(
                RunId(row["id"]),
                " ".join(row["prompt"].split())[:_INSTRUCTION_PREVIEW_CHARS]
                if previews
                else row["prompt"],
                cast(RunStatus, row["status"]),
                row["created_at"],
                tuple(by_run.get(RunId(row["id"]), [])),
                InstructionId(row["prompt_ref"]) if row["prompt_ref"] else None,
                _read_usage(row),
                _read_metrics(row),
            )
            async for row in cursor.mappings()
        ]
    return tuple(views)


async def read_session_usage(
    connection: AsyncConnection, session_id: str
) -> SessionUsage | None:
    rows = (
        await connection.execute(
            select(runs.c.status, *_USAGE_COLUMNS)
            .where(runs.c.session_id == session_id)
            .order_by(run_rowid)
        )
    ).mappings()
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
            return (
                await connection.scalar(
                    select(runs.c.id).where(
                        runs.c.id == run_id.value, runs.c.status == "running"
                    )
                )
            ) is not None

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
        # SQLite INDEXED BY keeps cursor ordering from favoring a full run-event scan.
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
            rows = (
                (
                    await connection.execute(
                        select(*instruction_columns)
                        .outerjoin_from(
                            runs,
                            run_follow_ups,
                            (run_follow_ups.c.run_id == runs.c.id)
                            & (run_follow_ups.c.delivered == 0)
                            & (runs.c.status == "running"),
                        )
                        .outerjoin_from(
                            run_follow_ups,
                            instructions,
                            instructions.c.id == run_follow_ups.c.instruction_id,
                        )
                        .where(runs.c.id == run_id.value)
                        .order_by(follow_up_rowid)
                    )
                )
                .mappings()
                .all()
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
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            if not await session_exists(connection, session_id):
                return None
            views = await read_run_views(connection, session_id.value, after=after)
            if after is None:
                usage = SessionUsage.from_runs(
                    (run.status, run.usage, run.metrics) for run in views
                )
            else:
                # A delta carries totals for the whole session, without loading older instructions.
                usage = await read_session_usage(connection, session_id.value)
            return SessionRunPage(views, usage)

    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            views = await read_run_views(connection, session_id.value, run_id.value)
            view = next(iter(views), None)
            if view is None:
                return None
            summary = (
                await connection.execute(
                    select(runs.c.summary_title, runs.c.summary).where(
                        runs.c.session_id == session_id.value,
                        runs.c.id == run_id.value,
                    )
                )
            ).one()
            if summary.summary_title is not None and summary.summary is not None:
                return replace(
                    view, summary=RunSummary(summary.summary_title, summary.summary)
                )
            return view

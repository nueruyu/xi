from typing import cast

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.sql import ColumnElement
from xi_db import runs, tool_executions

from ...domain.exceptions import ConflictError
from ...domain.run import RunId
from ...domain.session import SessionId
from ...domain.tool_execution import (
    ToolExecution,
    ToolExecutionId,
    ToolExecutionRepository,
    ToolExecutionState,
    ToolExecutionSummary,
)
from ._database import SqliteDatabase

_summary_json = TypeAdapter(ToolExecutionSummary)


class SqliteToolExecutionRepository(ToolExecutionRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def add(self, execution: ToolExecution) -> None:
        async with self._db.write_connection() as connection:
            result = await connection.execute(
                insert(tool_executions)
                .values(
                    id=execution.id.value,
                    run_id=execution.run_id.value,
                    call_id=execution.call_id,
                    name=execution.name,
                    arguments=execution.arguments,
                    state=execution.state,
                )
                .on_conflict_do_nothing()
            )
            if result.rowcount != 1:
                raise ConflictError("This tool call or execution ID was already used.")

    async def get(self, run_id: RunId, call_id: str) -> ToolExecution | None:
        return await self._find(
            tool_executions.c.run_id == run_id.value,
            tool_executions.c.call_id == call_id,
        )

    async def get_in_session(
        self, session_id: SessionId, execution_id: ToolExecutionId
    ) -> ToolExecution | None:
        return await self._find(
            tool_executions.c.id == execution_id.value,
            tool_executions.c.run_id.in_(
                select(runs.c.id).where(runs.c.session_id == session_id.value)
            ),
        )

    async def _find(self, *conditions: ColumnElement[bool]) -> ToolExecution | None:
        async with self._db.connection() as connection:
            rows = await connection.execute(select(tool_executions).where(*conditions))
            row = rows.mappings().one_or_none()
        if row is None:
            return None
        return ToolExecution(
            ToolExecutionId(row["id"]),
            RunId(row["run_id"]),
            row["call_id"],
            row["name"],
            row["arguments"],
            cast(ToolExecutionState, row["state"]),
            row["result"],
            _summary_json.validate_json(row["summary"]) if row["summary"] else None,
        )

    async def save(self, execution: ToolExecution) -> None:
        async with self._db.write_connection() as connection:
            result = await connection.execute(
                tool_executions.update()
                .where(tool_executions.c.id == execution.id.value)
                .values(
                    state=execution.state,
                    result=execution.result,
                    summary=_summary_json.dump_json(execution.summary).decode()
                    if execution.summary is not None
                    else None,
                )
            )
            if result.rowcount != 1:
                raise ConflictError("Tool execution not found.")

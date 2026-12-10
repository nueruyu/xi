import json
from collections.abc import Mapping, Sequence
from typing import cast

from sqlalchemy import Integer, func, literal_column, select
from sqlalchemy.engine import RowMapping as Row
from sqlalchemy.ext.asyncio import AsyncConnection
from xi_db import instructions, run_events, run_follow_ups, runs, sessions

from ...domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from ...domain.environment_config import DEFAULT_HTTPS_HOSTS
from ...domain.run import (
    Instruction,
    InstructionId,
    Run,
    RunId,
    RunInput,
    RunStatus,
    RunSummary,
)
from ...domain.session import Session, SessionId

run_rowid = literal_column("runs.rowid", Integer)
follow_up_rowid = literal_column("run_follow_ups.rowid", Integer)


async def fetch_rows(
    connection: AsyncConnection,
    statement: str,
    parameters: tuple[object, ...] | Mapping[str, object] = (),
) -> Sequence[Row]:
    return (
        (await connection.exec_driver_sql(statement, parameters or None))
        .mappings()
        .all()
    )


def environment_spec(row: Row) -> EnvironmentSpec:
    repositories = repository_names(row)
    return EnvironmentSpec(
        row["name"],
        row["image"],
        tuple(RepositorySource(slug) for slug in repositories),
        row["environment_policy"],
        tuple(json.loads(row["default_https_hosts"]))
        if "default_https_hosts" in row.keys()
        else DEFAULT_HTTPS_HOSTS,
    )


async def session_exists(connection: AsyncConnection, session_id: SessionId) -> bool:
    return (
        await connection.scalar(
            select(sessions.c.id).where(sessions.c.id == session_id.value)
        )
    ) is not None


async def session_event_cursor(connection: AsyncConnection, session_id: str) -> int:
    # One indexed max per run, rather than visiting every event in the session.
    last_event = select(func.max(run_events.c.id)).where(
        run_events.c.run_id == runs.c.id
    )
    result = await connection.execute(
        select(func.coalesce(func.max(last_event.scalar_subquery()), 0))
        .select_from(runs)
        .where(runs.c.session_id == session_id)
    )
    return int(result.scalar_one())


def repository_names(row: Row) -> list[str]:
    return cast(list[str], json.loads(row["repositories"]))


def repository_slugs(spec: EnvironmentSpec) -> str:
    return json.dumps([repo.slug for repo in spec.repositories])


def session_from_row(row: Row) -> Session:
    active_run_id: str | None = row["active_run_id"]
    return Session(
        SessionId(row["id"]),
        EnvironmentId(row["environment_id"]),
        environment_spec(row),
        row["title"],
        row["created_at"],
        bool(row["deleting"]),
        RunId(active_run_id) if active_run_id is not None else None,
        row["session_policy"],
    )


instruction_columns = (
    instructions.c.id.label("instruction_id"),
    instructions.c.prompt,
    instructions.c.created_at.label("instruction_created_at"),
)

run_details = select(runs, *instruction_columns).join(
    instructions, instructions.c.id == runs.c.initial_instruction_id
)

run_inputs = select(*instruction_columns, run_follow_ups.c.delivered).join_from(
    run_follow_ups, instructions, instructions.c.id == run_follow_ups.c.instruction_id
)


def instruction_from_row(row: Row) -> Instruction:
    return Instruction(
        InstructionId(row["instruction_id"]),
        row["prompt"],
        row["instruction_created_at"],
    )


def input_from_row(row: Row) -> RunInput:
    return RunInput(instruction_from_row(row), bool(row["delivered"]))


def run_from_row(row: Row, inputs: tuple[RunInput, ...] = ()) -> Run:
    return Run(
        RunId(row["id"]),
        SessionId(row["session_id"]),
        instruction_from_row(row),
        cast(RunStatus, row["status"]),
        row["created_at"],
        inputs,
        row["outcome_text"],
        RunSummary(row["summary_title"], row["summary"])
        if row["summary_title"] is not None and row["summary"] is not None
        else None,
    )

import json
from typing import cast

from aiosqlite import Connection, Row

from ...domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from ...domain.run import (
    Instruction,
    InstructionId,
    Run,
    RunId,
    RunInput,
    RunStatus,
    ToolExecution,
)
from ...domain.session import Session, SessionId


def environment_spec(row: Row) -> EnvironmentSpec:
    repositories = repository_names(row)
    return EnvironmentSpec(
        row["name"],
        row["image"],
        tuple(RepositorySource(slug) for slug in repositories),
        tuple(cast(list[str], json.loads(row["https_hosts"]))),
        row["environment_policy"],
    )


async def session_exists(connection: Connection, session_id: SessionId) -> bool:
    rows = await connection.execute_fetchall(
        "SELECT 1 FROM sessions WHERE id = ?", (session_id.value,)
    )
    return bool(rows)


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


run_details = """
SELECT r.*, i.id AS instruction_id, i.prompt, i.created_at AS instruction_created_at
FROM runs AS r JOIN instructions AS i ON i.id = r.initial_instruction_id
"""


run_inputs = """
SELECT f.run_id, i.id AS instruction_id, i.prompt, i.created_at AS instruction_created_at, f.delivered
FROM run_follow_ups AS f JOIN instructions AS i ON i.id = f.instruction_id
"""


def _instruction_from_row(row: Row) -> Instruction:
    return Instruction(
        InstructionId(row["instruction_id"]),
        row["prompt"],
        row["instruction_created_at"],
    )


def input_from_row(row: Row) -> RunInput:
    return RunInput(_instruction_from_row(row), bool(row["delivered"]))


def run_from_row(
    row: Row, inputs: tuple[RunInput, ...] = (), tools: tuple[ToolExecution, ...] = ()
) -> Run:
    return Run(
        RunId(row["id"]),
        SessionId(row["session_id"]),
        _instruction_from_row(row),
        cast(RunStatus, row["status"]),
        row["created_at"],
        inputs,
        row["outcome_text"],
        tools,
    )

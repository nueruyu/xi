import json
from typing import cast

from aiosqlite import Row

from ...application.sessions import RunEvent, RunSummary
from ...domain.environment import EnvironmentId, EnvironmentSpec, RepositorySource
from ...domain.session import (
    Instruction,
    InstructionId,
    Publication,
    Run,
    RunId,
    RunInput,
    RunStatus,
    Session,
    SessionId,
)


def environment_spec(row: Row) -> EnvironmentSpec:
    repositories = cast(list[str], json.loads(row["repositories"]))
    return EnvironmentSpec(
        row["name"],
        row["image"],
        tuple(RepositorySource(slug) for slug in repositories),
    )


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
    )


# Older workbench databases store the run grant beside the initial instruction.
run_details = """
SELECT r.*, i.id AS instruction_id, i.prompt, i.publication, i.created_at AS instruction_created_at
FROM runs AS r JOIN instructions AS i ON i.id = r.initial_instruction_id
"""


def _instruction_from_row(row: Row) -> Instruction:
    return Instruction(
        InstructionId(row["instruction_id"]),
        row["prompt"],
        row["instruction_created_at"],
    )


def input_from_row(row: Row) -> RunInput:
    return RunInput(_instruction_from_row(row), bool(row["delivered"]))


def run_from_row(row: Row, inputs: tuple[RunInput, ...] = ()) -> Run:
    return Run(
        RunId(row["id"]),
        SessionId(row["session_id"]),
        _instruction_from_row(row),
        cast(Publication, row["publication"]),
        cast(RunStatus, row["status"]),
        row["created_at"],
        inputs,
    )


def run_summary_from_row(row: Row) -> RunSummary:
    return RunSummary(
        RunId(row["id"]),
        row["prompt"],
        cast(Publication, row["publication"]),
        cast(RunStatus, row["status"]),
        row["created_at"],
    )


def event_from_row(row: Row) -> RunEvent:
    return RunEvent(
        RunId(row["run_id"]),
        row["kind"],
        row["text"],
        row["detail"],
        row["repository"],
        row["id"],
    )

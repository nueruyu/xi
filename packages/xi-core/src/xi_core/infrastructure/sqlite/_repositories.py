import json
from typing import cast

from aiosqlite import Row

from ...domain.environment import (
    Environment,
    EnvironmentRepository,
    EnvironmentSpec,
    RepositorySource,
)
from ...domain.session import (
    Instruction,
    Publication,
    Run,
    RunEvent,
    RunRepository,
    RunStatus,
    Session,
    SessionRepository,
)
from ._database import SqliteDatabase


def environment_spec(row: Row) -> EnvironmentSpec:
    repositories = cast(list[str], json.loads(row["repositories"]))
    return EnvironmentSpec(
        row["name"],
        row["image"],
        tuple(RepositorySource(slug) for slug in repositories),
    )


def session_from_row(row: Row) -> Session:
    return Session(
        row["id"],
        row["environment_id"],
        environment_spec(row),
        row["title"],
        row["created_at"],
        bool(row["deleting"]),
    )


run_details = """
SELECT r.*, i.prompt, i.publication, i.created_at AS instruction_created_at
FROM runs AS r JOIN instructions AS i ON i.id = r.initial_instruction_id
"""


def run_from_row(row: Row) -> Run:
    return Run(
        row["id"],
        Instruction(
            row["initial_instruction_id"],
            row["session_id"],
            row["prompt"],
            cast(Publication, row["publication"]),
            row["instruction_created_at"],
        ),
        cast(RunStatus, row["status"]),
        row["created_at"],
    )


def event_from_row(row: Row) -> RunEvent:
    return RunEvent(
        row["run_id"],
        row["kind"],
        row["text"],
        row["detail"],
        row["repository"],
        row["id"],
    )


def _repos(spec: EnvironmentSpec) -> str:
    return json.dumps([repo.slug for repo in spec.repositories])


class SqliteEnvironments(EnvironmentRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def get(self, environment_id: str) -> Environment | None:
        async with self._db.connection() as connection:
            async with connection.execute(
                "SELECT * FROM environments WHERE id = ?", (environment_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return (
                    None
                    if row is None
                    else Environment(row["id"], environment_spec(row))
                )

    async def list(self) -> list[Environment]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                "SELECT * FROM environments ORDER BY name, id"
            )
            return [Environment(row["id"], environment_spec(row)) for row in rows]

    async def save(self, environment: Environment) -> None:
        spec = environment.spec
        async with self._db.write_connection() as connection:
            await connection.execute(
                """INSERT INTO environments VALUES (?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET name=excluded.name,
                   image=excluded.image, repositories=excluded.repositories""",
                (environment.id, spec.name, spec.image, _repos(spec)),
            )


class SqliteSessions(SessionRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def get(self, session_id: str) -> Session | None:
        async with self._db.connection() as connection:
            async with connection.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return None if row is None else session_from_row(row)

    async def add(self, session: Session) -> None:
        spec = session.environment
        async with self._db.write_connection() as connection:
            await connection.execute(
                "INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    session.id,
                    session.environment_id,
                    spec.name,
                    spec.image,
                    _repos(spec),
                    session.title,
                    session.created_at,
                ),
            )

    async def add_instruction(self, instruction: Instruction) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                """INSERT INTO instructions (id, session_id, prompt, publication, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    instruction.id,
                    instruction.session_id,
                    instruction.prompt,
                    instruction.publication,
                    instruction.created_at,
                ),
            )

    async def mark_deleting(self, session_id: str) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                "UPDATE sessions SET deleting = 1 WHERE id = ?", (session_id,)
            )

    async def delete(self, session_id: str) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute("DELETE FROM sessions WHERE id = ?", (session_id,))


class SqliteRuns(RunRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def add(self, run: Run) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                """INSERT INTO runs (id, session_id, initial_instruction_id, status, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    run.id,
                    run.session_id,
                    run.initial_instruction.id,
                    run.status,
                    run.created_at,
                ),
            )

    async def has_active(self, session_id: str) -> bool:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                "SELECT 1 FROM runs WHERE session_id = ? AND status IN ('queued', 'running')",
                (session_id,),
            )
            return bool(rows)

    async def next_queued(self) -> Run | None:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                run_details
                + """
                WHERE r.status = 'queued' AND NOT EXISTS (
                    SELECT 1 FROM runs AS running
                    WHERE running.session_id = r.session_id AND running.status = 'running'
                )
                ORDER BY r.rowid LIMIT 1"""
            )
            row = next(iter(rows), None)
            return None if row is None else run_from_row(row)

    async def previous(self, run: Run) -> list[str]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                """SELECT id FROM runs WHERE session_id = ?
                   AND rowid < (SELECT rowid FROM runs WHERE id = ?)
                   ORDER BY rowid DESC""",
                (run.session_id, run.id),
            )
            return [str(row["id"]) for row in rows]

    async def running(self) -> list[Run]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                run_details + " WHERE r.status = 'running'"
            )
            return [run_from_row(row) for row in rows]

    async def update_status(self, run_id: str, status: RunStatus) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                "UPDATE runs SET status = ? WHERE id = ?", (status, run_id)
            )

    async def append(self, event: RunEvent) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                """INSERT INTO run_events (run_id, kind, text, detail, repository)
                   VALUES (?, ?, ?, ?, ?)""",
                (event.run_id, event.kind, event.text, event.detail, event.repository),
            )

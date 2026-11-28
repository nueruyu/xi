import json

from ...domain.environment import Environment, EnvironmentId, EnvironmentRepository
from ._database import SqliteDatabase
from ._rows import environment_spec, repository_slugs


class SqliteEnvironments(EnvironmentRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def get(self, environment_id: EnvironmentId) -> Environment | None:
        async with self._db.connection() as connection:
            async with connection.execute(
                "SELECT * FROM environments WHERE id = ?", (environment_id.value,)
            ) as cursor:
                row = await cursor.fetchone()
                return (
                    None
                    if row is None
                    else Environment(EnvironmentId(row["id"]), environment_spec(row))
                )

    async def list(self) -> list[Environment]:
        async with self._db.connection() as connection:
            rows = await connection.execute_fetchall(
                "SELECT * FROM environments ORDER BY name, id"
            )
            return [
                Environment(EnvironmentId(row["id"]), environment_spec(row))
                for row in rows
            ]

    async def save(self, environment: Environment) -> None:
        spec = environment.spec
        async with self._db.write_connection() as connection:
            await connection.execute(
                """INSERT INTO environments (id, name, image, repositories, https_hosts, environment_policy) VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET name=excluded.name,
                   image=excluded.image, repositories=excluded.repositories, https_hosts=excluded.https_hosts, environment_policy=excluded.environment_policy""",
                (
                    environment.id.value,
                    spec.name,
                    spec.image,
                    repository_slugs(spec),
                    json.dumps(spec.https_hosts),
                    spec.repository_policy,
                ),
            )

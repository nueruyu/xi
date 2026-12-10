from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from xi_db import environments

from ...domain.environment import Environment, EnvironmentId, EnvironmentRepository
from ._database import SqliteDatabase
from ._rows import environment_spec, repository_slugs


class SqliteEnvironmentRepository(EnvironmentRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def get(self, environment_id: EnvironmentId) -> Environment | None:
        async with self._db.connection() as connection:
            result = await connection.execute(
                select(environments).where(environments.c.id == environment_id.value)
            )
            row = result.mappings().one_or_none()
            return (
                None
                if row is None
                else Environment(EnvironmentId(row["id"]), environment_spec(row))
            )

    async def list(self) -> list[Environment]:
        async with self._db.connection() as connection:
            result = await connection.execute(
                select(environments).order_by(environments.c.name, environments.c.id)
            )
            return [
                Environment(EnvironmentId(row["id"]), environment_spec(row))
                for row in result.mappings()
            ]

    async def save(self, environment: Environment) -> None:
        spec = environment.spec
        values = {
            "name": spec.name,
            "image": spec.image,
            "repositories": repository_slugs(spec),
            "environment_policy": spec.policy,
        }
        statement = insert(environments).values(id=environment.id.value, **values)
        async with self._db.write_connection() as connection:
            await connection.execute(
                statement.on_conflict_do_update(
                    index_elements=(environments.c.id,), set_=values
                )
            )

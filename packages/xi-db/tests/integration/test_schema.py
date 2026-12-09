import tomllib
from collections.abc import Sequence
from pathlib import Path

import aiosqlite
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from xi_db import create_sqlite_engine, metadata, upgrade_database
from xi_db._migrations import initialize_schema


async def test_initialize_schema_migrates_stored_environment_policy() -> None:
    async with aiosqlite.connect(":memory:", isolation_level=None) as connection:
        connection.row_factory = aiosqlite.Row
        await connection.executescript("""
            CREATE TABLE environments (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, image TEXT NOT NULL,
                repositories TEXT NOT NULL, https_hosts TEXT NOT NULL
            );
            INSERT INTO environments VALUES
                ('env', 'Env', 'image', '[]', '["Example.COM","example.com"]'),
                ('offline', 'Offline', 'image', '[]', '[]');
            """)

        await initialize_schema(connection)
        await initialize_schema(connection)

        rows = await connection.execute_fetchall(
            "SELECT id, environment_policy FROM environments ORDER BY id"
        )
        policies = {row["id"]: tomllib.loads(row["environment_policy"]) for row in rows}
        assert policies == {
            "env": {
                "network": {
                    "allowed_https_hosts": {"inherit": False, "add": ["example.com"]}
                },
                "web_research": {"mode": "allowlist", "allowed_hosts": ["example.com"]},
            },
            "offline": {
                "network": {"allowed_https_hosts": {"inherit": False, "add": []}},
                "web_research": {"mode": "disabled"},
            },
        }


async def test_new_and_unversioned_databases_use_the_same_revision(
    tmp_path: Path,
) -> None:
    legacy = tmp_path / "legacy.sqlite3"
    async with aiosqlite.connect(legacy, isolation_level=None) as connection:
        connection.row_factory = aiosqlite.Row
        await initialize_schema(connection)
        await connection.execute(
            "INSERT INTO environments(id,name,image,repositories) VALUES ('old','Old','python','[]')"
        )

    schemas: list[Sequence[tuple[str, str]]] = []
    for path in (tmp_path / "new.sqlite3", legacy):
        engine = create_sqlite_engine(path)
        await upgrade_database(engine)
        await upgrade_database(engine)
        async with engine.connect() as connection:
            revision = await connection.run_sync(
                lambda conn: MigrationContext.configure(conn).get_current_revision()
            )
            assert revision == "0001_xi_sqlite"
            schema_changes = await connection.run_sync(
                lambda conn: compare_metadata(
                    MigrationContext.configure(conn), metadata
                )
            )
            assert schema_changes == []
            assert (
                await connection.exec_driver_sql("PRAGMA foreign_keys")
            ).scalar() == 1
            assert (
                await connection.exec_driver_sql("PRAGMA journal_mode")
            ).scalar() == "wal"
            schema = await connection.exec_driver_sql(
                "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name"
            )
            schemas.append([(name, sql) for name, sql in schema.tuples()])
            environments = await connection.exec_driver_sql(
                "SELECT id FROM environments"
            )
            assert environments.scalars().all() == (["old"] if path == legacy else [])

    assert schemas[0] == schemas[1]

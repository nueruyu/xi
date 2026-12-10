import tomllib
from argparse import Namespace
from collections.abc import Sequence
from pathlib import Path

import aiosqlite
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy.exc import IntegrityError, OperationalError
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
            assert revision == "0006_remove_activity_triggers"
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


async def test_standalone_alembic_can_check_but_cannot_upgrade_database(
    tmp_path: Path,
) -> None:
    path = tmp_path / "xi #workbench.sqlite3"
    async with aiosqlite.connect(path, isolation_level=None) as connection:
        connection.row_factory = aiosqlite.Row
        await initialize_schema(connection)
        await connection.executescript("""
            DROP TABLE inference_usage;
            DROP TABLE run_metrics;
            CREATE TABLE run_usage (run_id TEXT PRIMARY KEY, summary TEXT NOT NULL);
            """)

    config = Config(
        str(Path(__file__).resolve().parents[2] / "alembic.ini"),
        cmd_opts=Namespace(x=[f"database={path}"]),
    )
    with pytest.raises(RuntimeError, match="Start Xi to upgrade"):
        command.upgrade(config, "head")
    async with aiosqlite.connect(path) as connection:
        assert not await connection.execute_fetchall(
            "SELECT name FROM sqlite_master "
            "WHERE name IN ('inference_usage', 'run_metrics', 'alembic_version')"
        )

    engine = create_sqlite_engine(path)
    await upgrade_database(engine)
    command.check(config)
    with pytest.raises(OperationalError, match="readonly database"):
        command.stamp(config, "base", purge=True)
    async with engine.connect() as connection:
        versions = await connection.exec_driver_sql(
            "SELECT version_num FROM alembic_version"
        )
        assert versions.scalar_one() == "0006_remove_activity_triggers"


async def test_database_has_no_activity_triggers(tmp_path: Path) -> None:
    engine = create_sqlite_engine(tmp_path / "recency.sqlite3")
    await upgrade_database(engine)
    async with engine.begin() as connection:
        await connection.exec_driver_sql(
            "INSERT INTO environments (id, name, image, repositories) "
            "VALUES ('env', 'Env', 'python', '[]')"
        )
        await connection.exec_driver_sql(
            "INSERT INTO sessions "
            "(id, environment_id, name, image, repositories, created_at, updated_at) "
            "VALUES ('s', 'env', 'Env', 'python', '[]', '2026-01-01', '2026-01-01')"
        )
        await connection.exec_driver_sql(
            "INSERT INTO instructions (id, session_id, prompt, created_at) "
            "VALUES ('i', 's', 'Inspect', '2026-01-01')"
        )
        await connection.exec_driver_sql(
            "INSERT INTO runs (id, session_id, initial_instruction_id, status, created_at) "
            "VALUES ('r', 's', 'i', 'completed', '2026-01-01')"
        )

        await connection.exec_driver_sql(
            "INSERT INTO run_events (run_id, kind, text) VALUES ('r', 'usage_updated', '')"
        )
        assert (
            await connection.exec_driver_sql("SELECT updated_at FROM sessions")
        ).scalar_one() == "2026-01-01"
        assert (
            await connection.exec_driver_sql("SELECT kind FROM run_events")
        ).scalar_one() == "usage_updated"

        await connection.exec_driver_sql(
            "INSERT INTO run_events (run_id, kind, text) VALUES ('r', 'text', 'Done')"
        )
        assert (
            await connection.exec_driver_sql("SELECT updated_at FROM sessions")
        ).scalar_one() == "2026-01-01"
        assert not (
            await connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            )
        ).scalars().all()


async def test_database_errors_hide_bound_values(tmp_path: Path) -> None:
    engine = create_sqlite_engine(tmp_path / "test.sqlite3")
    await upgrade_database(engine)
    async with engine.connect() as connection:
        with pytest.raises(
            IntegrityError, match="FOREIGN KEY constraint failed"
        ) as error:
            await connection.exec_driver_sql(
                "INSERT INTO run_events (run_id, kind, text) VALUES (?, ?, ?)",
                ("missing-run", "text", "private message marker"),
            )
    assert "private message marker" not in str(error.value)


async def test_versioned_database_preserves_names_and_run_summaries(
    tmp_path: Path,
) -> None:
    path = tmp_path / "versioned.sqlite3"
    async with aiosqlite.connect(path, isolation_level=None) as connection:
        connection.row_factory = aiosqlite.Row
        await initialize_schema(connection)
        await connection.executescript("""
            CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY);
            INSERT INTO alembic_version VALUES ('0001_xi_sqlite');
            INSERT INTO environments(id,name,image,repositories) VALUES ('env','Env','python','[]');
            INSERT INTO sessions(id,environment_id,name,image,repositories,title,created_at)
                VALUES ('s','env','Env','python','[]','Saved name','2026-01-01');
            INSERT INTO instructions(id,session_id,prompt,created_at)
                VALUES ('i','s','Inspect','2026-01-01');
            INSERT INTO runs(id,session_id,initial_instruction_id,status,created_at,summary_title,summary)
                VALUES ('r','s','i','completed','2026-01-01','Inspect','Inspected');
            """)
    engine = create_sqlite_engine(path)
    await upgrade_database(engine)
    await upgrade_database(engine)
    async with engine.connect() as connection:
        assert (
            await connection.exec_driver_sql("SELECT title FROM sessions")
        ).scalar_one() == "Saved name"
        assert (
            await connection.exec_driver_sql("SELECT summary FROM runs WHERE id = 'r'")
        ).scalar_one() == "Inspected"
        assert (
            await connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE name = 'session_summary_inputs'"
            )
        ).scalar_one_or_none() is None
        await connection.exec_driver_sql(
            "INSERT INTO session_summaries (session_id, last_run_id, content) "
            "VALUES ('s', 'r', 'Work')"
        )
        assert (
            await connection.exec_driver_sql("SELECT title FROM session_summaries")
        ).scalar_one() is None
        await connection.exec_driver_sql("UPDATE sessions SET title = NULL")
        assert (
            await connection.exec_driver_sql("SELECT title FROM sessions")
        ).scalar_one() is None

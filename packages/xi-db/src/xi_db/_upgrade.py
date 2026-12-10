from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from ._migrations import initialize_schema

_BASELINE = "0001_xi_sqlite"


async def upgrade_database(engine: AsyncEngine) -> None:
    config = Config()
    config.set_main_option("script_location", "xi_db:_revisions")
    heads = set(ScriptDirectory.from_config(config).get_heads())
    async with engine.connect() as connection:
        (await connection.exec_driver_sql("PRAGMA journal_mode = WAL")).close()
        versions = await connection.run_sync(
            lambda conn: MigrationContext.configure(conn).get_current_heads()
        )
        if versions and set(versions) == heads:
            return
        legacy = not versions and await connection.run_sync(_has_legacy_tables)
        await connection.rollback()

        if legacy:
            # These pre-Alembic upgrades retain their own transaction boundaries.
            await connection.run_sync(initialize_schema)
            await connection.rollback()

        # A batch revision may rebuild a referenced table. Defer enforcement
        # until the replacement table and all its references are in place.
        await connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
        await connection.exec_driver_sql("BEGIN IMMEDIATE")
        await connection.run_sync(_run_revisions, config, legacy)
        violations = await connection.exec_driver_sql("PRAGMA foreign_key_check")
        violation = violations.first()
        if violation is not None:
            table, rowid, parent, _ = violation
            raise RuntimeError(
                f"Xi database upgrade left a broken reference from {table} row {rowid} to {parent}."
            )
        await connection.commit()


def _has_legacy_tables(connection: Connection) -> bool:
    return bool(
        {"environments", "sessions", "runs"}.intersection(
            inspect(connection).get_table_names()
        )
    )


def _run_revisions(connection: Connection, config: Config, legacy: bool) -> None:
    config.attributes["connection"] = connection
    if legacy:
        command.stamp(config, _BASELINE)
    command.upgrade(config, "head")

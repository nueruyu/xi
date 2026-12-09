from pathlib import Path

from aiosqlite import Connection as DriverConnection
from sqlalchemy import URL, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from ._dialect import ASYNC_SQLITE_DIALECT

_BUSY_TIMEOUT_SECONDS = 10


def create_sqlite_engine(path: Path) -> AsyncEngine:
    engine = create_async_engine(
        URL.create(f"sqlite+{ASYNC_SQLITE_DIALECT}", database=str(path)),
        # One connection per scope, as before. Xi explicitly begins snapshots and
        # takes the write lock with BEGIN IMMEDIATE.
        poolclass=NullPool,
        connect_args={"isolation_level": None, "timeout": _BUSY_TIMEOUT_SECONDS},
    )
    event.listen(engine.sync_engine, "connect", _enable_foreign_keys)
    return engine


def _enable_foreign_keys(connection: DBAPIConnection, _: object) -> None:
    cursor = connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys = ON")
    finally:
        cursor.close()


async def sqlite_driver(connection: AsyncConnection) -> DriverConnection:
    raw = await connection.get_raw_connection()
    driver: object = raw.driver_connection
    if not isinstance(driver, DriverConnection):
        raise RuntimeError("Xi requires the aiosqlite driver.")
    return driver

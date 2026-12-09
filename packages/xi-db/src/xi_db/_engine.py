from collections.abc import Callable
from pathlib import Path

from sqlalchemy import URL, event
from sqlalchemy.dialects.sqlite.aiosqlite import AsyncAdapt_aiosqlite_connection
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from ._dialect import ASYNC_SQLITE_DIALECT

_BUSY_TIMEOUT_SECONDS = 10


def create_sqlite_engine(
    path: Path, *, patch_line_count: Callable[[str], int] | None = None
) -> AsyncEngine:
    engine = create_async_engine(
        URL.create(f"sqlite+{ASYNC_SQLITE_DIALECT}", database=str(path)),
        # One connection per scope, as before. Xi explicitly begins snapshots and
        # takes the write lock with BEGIN IMMEDIATE.
        poolclass=NullPool,
        connect_args={"isolation_level": None, "timeout": _BUSY_TIMEOUT_SECONDS},
        hide_parameters=True,
    )

    @event.listens_for(engine.sync_engine, "connect")
    def configure_connection(
        connection: AsyncAdapt_aiosqlite_connection, _: object
    ) -> None:
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
        finally:
            cursor.close()
        if patch_line_count is not None:
            connection.create_function(
                "xi_patch_lines", 1, patch_line_count, deterministic=True
            )

    return engine

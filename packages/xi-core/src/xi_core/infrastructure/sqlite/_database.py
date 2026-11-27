from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path

import aiosqlite

_schema = """
CREATE TABLE IF NOT EXISTS environments (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    image TEXT NOT NULL,
    repositories TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    environment_id TEXT NOT NULL REFERENCES environments(id),
    name TEXT NOT NULL,
    image TEXT NOT NULL,
    repositories TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    deleting INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL,
    publication TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_by_session ON runs(session_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_run_per_session ON runs(session_id)
    WHERE status IN ('queued', 'running');
CREATE TABLE IF NOT EXISTS run_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    detail TEXT,
    repository TEXT
);
CREATE INDEX IF NOT EXISTS run_events_by_run ON run_events(run_id, id);
"""


class SqliteDatabase:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._active = ContextVar[aiosqlite.Connection | None](
            "sqlite_transaction", default=None
        )

    @asynccontextmanager
    async def _open(self) -> AsyncGenerator[aiosqlite.Connection]:
        async with aiosqlite.connect(
            self._path, isolation_level=None, timeout=10
        ) as connection:
            connection.row_factory = aiosqlite.Row
            await connection.execute("PRAGMA foreign_keys = ON")
            yield connection

    async def initialize(self) -> None:
        self._path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        async with self._open() as connection:
            await connection.execute("PRAGMA journal_mode = WAL")
            await connection.executescript(_schema)

    @asynccontextmanager
    async def connection(self) -> AsyncGenerator[aiosqlite.Connection]:
        connection = self._active.get()
        if connection is None:
            async with self._open() as reader:
                yield reader
        else:
            yield connection

    @asynccontextmanager
    async def transaction_scope(self) -> AsyncGenerator[None]:
        if self._active.get() is not None:
            raise RuntimeError("Transaction scopes must not overlap in the same task.")
        async with self._open() as connection:
            await connection.execute("BEGIN IMMEDIATE")
            token = self._active.set(connection)
            try:
                yield
            except BaseException:
                await connection.rollback()
                raise
            else:
                await connection.commit()
            finally:
                self._active.reset(token)

    @asynccontextmanager
    async def write_connection(self) -> AsyncGenerator[aiosqlite.Connection]:
        connection = self._active.get()
        if connection is None:
            raise RuntimeError("Database writes require a transaction scope.")
        yield connection

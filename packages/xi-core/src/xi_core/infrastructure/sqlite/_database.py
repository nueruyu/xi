from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from contextvars import ContextVar
from pathlib import Path

import aiosqlite

from ...application import TransactionScope

_instruction_table = """
CREATE TABLE IF NOT EXISTS instructions (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL,
    publication TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (id, session_id)
);
"""

_run_columns = """
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    initial_instruction_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (initial_instruction_id, session_id)
        REFERENCES instructions(id, session_id) ON DELETE CASCADE
"""

_schema = f"""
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
    deleting INTEGER NOT NULL DEFAULT 0,
    active_run_id TEXT REFERENCES runs(id)
);
{_instruction_table}
CREATE TABLE IF NOT EXISTS runs ({_run_columns});
CREATE INDEX IF NOT EXISTS runs_by_session ON runs(session_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS one_executing_run_per_session ON runs(session_id)
    WHERE status IN ('running', 'stopping');
DROP INDEX IF EXISTS one_running_run_per_session;
CREATE TABLE IF NOT EXISTS run_follow_ups (
    instruction_id TEXT PRIMARY KEY REFERENCES instructions(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    delivered INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS run_follow_ups_pending ON run_follow_ups(run_id, delivered);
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


# The previous workbench stored the original user input on each run.
# Preserve run IDs and event cursors; an existing run supplies its input ID once.
_move_legacy_instructions = f"""
PRAGMA foreign_keys = OFF;
BEGIN IMMEDIATE;
{_instruction_table}
INSERT INTO instructions (id, session_id, prompt, publication, created_at)
    SELECT id, session_id, prompt, publication, created_at FROM runs;
CREATE TABLE upgraded_runs ({_run_columns});
INSERT INTO upgraded_runs (id, session_id, initial_instruction_id, status, created_at)
    SELECT id, session_id, id, status, created_at FROM runs ORDER BY rowid;
DROP TABLE runs;
ALTER TABLE upgraded_runs RENAME TO runs;
COMMIT;
PRAGMA foreign_keys = ON;
"""


_add_workspace_reservation = """
BEGIN IMMEDIATE;
ALTER TABLE sessions ADD COLUMN active_run_id TEXT REFERENCES runs(id);
UPDATE sessions SET active_run_id = (
    SELECT runs.id FROM runs
    WHERE runs.session_id = sessions.id AND runs.status IN ('running', 'stopping')
);
COMMIT;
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
            columns = await connection.execute_fetchall("PRAGMA table_info(runs)")
            if any(column["name"] == "prompt" for column in columns):
                await connection.executescript(_move_legacy_instructions)
            await connection.executescript(_schema)
            session_columns = await connection.execute_fetchall(
                "PRAGMA table_info(sessions)"
            )
            if not any(column["name"] == "active_run_id" for column in session_columns):
                await connection.executescript(_add_workspace_reservation)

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


class SqliteTransactionScope(TransactionScope):
    def __init__(self, database: SqliteDatabase) -> None:
        self._database = database

    def __call__(self) -> AbstractAsyncContextManager[None]:
        return self._database.transaction_scope()

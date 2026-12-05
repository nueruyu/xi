import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

import aiosqlite

from ...application import TransactionScope
from ._migrations import initialize_schema


class SqliteDatabase:
    def __init__(
        self, path: Path, *, on_commit: Callable[[], None] | None = None
    ) -> None:
        self._on_commit = on_commit
        self._path = path
        self._transactions: dict[asyncio.Task[object], aiosqlite.Connection] = {}

    def _active_connection(self) -> aiosqlite.Connection | None:
        owner = asyncio.current_task()
        return self._transactions.get(owner) if owner is not None else None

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
            await initialize_schema(connection)

    @asynccontextmanager
    async def connection(self) -> AsyncGenerator[aiosqlite.Connection]:
        connection = self._active_connection()
        if connection is None:
            async with self._open() as reader:
                yield reader
        else:
            yield connection

    @asynccontextmanager
    async def transaction_scope(self) -> AsyncGenerator[None]:
        owner = asyncio.current_task()
        if owner is None:
            raise RuntimeError("A transaction must run in an asyncio task.")
        if owner in self._transactions:
            raise RuntimeError("Transaction scopes must not overlap in the same task.")
        async with self._open() as connection:
            await connection.execute("BEGIN IMMEDIATE")
            self._transactions[owner] = connection
            try:
                yield
            except BaseException:
                await connection.rollback()
                raise
            else:
                await connection.commit()
                if self._on_commit is not None and connection.total_changes:
                    self._on_commit()
            finally:
                del self._transactions[owner]

    @asynccontextmanager
    async def write_connection(self) -> AsyncGenerator[aiosqlite.Connection]:
        connection = self._active_connection()
        if connection is None:
            raise RuntimeError("Database writes require a transaction scope.")
        yield connection


class SqliteTransactionScope(TransactionScope):
    def __init__(self, database: SqliteDatabase) -> None:
        self._database = database

    def __call__(self) -> AbstractAsyncContextManager[None]:
        return self._database.transaction_scope()

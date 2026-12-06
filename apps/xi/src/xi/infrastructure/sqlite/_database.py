import asyncio
import sqlite3
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

import aiosqlite

from ...application import (
    TransactionRunner,
    TransactionScope,
    complete_before_cancellation,
)
from ._migrations import initialize_schema


@dataclass(slots=True)
class _Transaction:
    connection: aiosqlite.Connection
    callbacks: list[Callable[[], None]]


class SqliteDatabase:
    def __init__(
        self, path: Path, *, on_commit: Callable[[], None] | None = None
    ) -> None:
        self._on_commit = on_commit
        self._path = path
        self._transactions: dict[asyncio.Task[object], _Transaction] = {}
        self._write_lock = asyncio.Lock()

    def _active_connection(self) -> aiosqlite.Connection | None:
        owner = asyncio.current_task()
        transaction = self._transactions.get(owner) if owner is not None else None
        return transaction.connection if transaction is not None else None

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
        # Publish in-memory effects before the next writer can commit.
        async with self._write_lock, self._open() as connection:
            await connection.execute("BEGIN IMMEDIATE")
            transaction = _Transaction(connection, [])
            self._transactions[owner] = transaction
            try:
                yield
            except BaseException:
                await connection.rollback()
                raise
            else:
                await complete_before_cancellation(self._commit(transaction))
            finally:
                del self._transactions[owner]

    def after_commit(self, callback: Callable[[], None]) -> None:
        owner = asyncio.current_task()
        transaction = self._transactions.get(owner) if owner is not None else None
        if transaction is None:
            raise RuntimeError("Commit callbacks require a transaction scope.")
        transaction.callbacks.append(callback)

    async def _commit(self, transaction: _Transaction) -> None:
        await transaction.connection.commit()
        for callback in transaction.callbacks:
            callback()
        if self._on_commit is not None and transaction.connection.total_changes:
            self._on_commit()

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


_T = TypeVar("_T")
_TRANSACTION_ATTEMPTS = 3
_TRANSACTION_RETRY_DELAY = 0.1
_RETRYABLE_SQLITE_ERRORS = {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}


class SqliteTransactionRunner(TransactionRunner):
    """Retry only transient SQLite contention, never arbitrary application errors."""

    def __init__(self, scope: TransactionScope) -> None:
        self._scope = scope

    async def run(self, operation: Callable[[], Awaitable[_T]]) -> _T:
        for attempt in range(_TRANSACTION_ATTEMPTS):
            try:
                async with self._scope():
                    return await operation()
            except sqlite3.OperationalError as error:
                code = getattr(error, "sqlite_errorcode", None)
                if (
                    not isinstance(code, int)
                    or code & 0xFF not in _RETRYABLE_SQLITE_ERRORS
                    or attempt + 1 == _TRANSACTION_ATTEMPTS
                ):
                    raise
                await asyncio.sleep(_TRANSACTION_RETRY_DELAY)
        raise AssertionError("Transaction attempts exhausted.")

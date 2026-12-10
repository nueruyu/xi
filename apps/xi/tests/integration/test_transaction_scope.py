import sqlite3
from pathlib import Path

import pytest
from xi.application.session_job import SessionJobService
from xi.domain.environment import (
    Environment,
    EnvironmentId,
    EnvironmentSpec,
    RepositorySource,
)
from xi.domain.run import RunId
from xi.domain.session import SessionId
from xi.domain.session_job import RunExecution
from xi.infrastructure.runtime import (
    InMemorySessionJobQueue,
    InMemorySessionJobRepository,
)
from xi.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironmentRepository,
    SqliteTransactionRunner,
    SqliteTransactionScope,
)


async def test_transaction_scope_commits_and_rolls_back(tmp_path: Path) -> None:
    notifications: list[str] = []
    db = SqliteDatabase(
        tmp_path / "xi.sqlite3", on_commit=lambda: notifications.append("committed")
    )
    await db.initialize()
    repository = SqliteEnvironmentRepository(db)
    spec = EnvironmentSpec("Test", "python", (RepositorySource("example/project"),))
    first, second = (
        Environment(EnvironmentId("first"), spec),
        Environment(EnvironmentId("second"), spec),
    )

    async with db.transaction_scope():
        await repository.save(first)
    with pytest.raises(RuntimeError, match="cancel write"):
        async with db.transaction_scope():
            await repository.save(second)
            assert await repository.get(second.id) == second
            async with db.connection() as connection:
                rows = await connection.exec_driver_sql(
                    "SELECT id FROM environments ORDER BY id"
                )
                assert rows.scalars().all() == ["first", "second"]
            raise RuntimeError("cancel write")

    assert await repository.list() == [first]
    async with db.transaction_scope():
        assert await repository.get(first.id) == first
    assert notifications == ["committed"]
    with pytest.raises(RuntimeError, match="require a transaction scope"):
        await repository.save(second)


async def test_background_task_has_its_own_transaction_after_parent_rollback(
    tmp_path: Path,
) -> None:
    import asyncio

    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    repository = SqliteEnvironmentRepository(db)
    spec = EnvironmentSpec("Test", "python", (RepositorySource("example/project"),))
    parent = Environment(EnvironmentId("parent"), spec)
    child = Environment(EnvironmentId("child"), spec)
    observed, proceed = asyncio.Event(), asyncio.Event()
    observed_parent: list[Environment | None] = []

    async def background() -> None:
        observed_parent.append(await repository.get(parent.id))
        observed.set()
        await proceed.wait()
        async with db.transaction_scope():
            await repository.save(child)

    task: asyncio.Task[None] | None = None
    async with asyncio.timeout(5):
        with pytest.raises(RuntimeError, match="roll back"):
            async with db.transaction_scope():
                await repository.save(parent)
                task = asyncio.create_task(background())
                await observed.wait()
                raise RuntimeError("roll back")
        proceed.set()
        assert task is not None
        await task
    assert observed_parent == [None]
    assert await repository.list() == [child]


async def test_session_job_queue_applies_only_committed_changes(tmp_path: Path) -> None:
    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    jobs = SessionJobService(InMemorySessionJobRepository())
    queue = InMemorySessionJobQueue(jobs, db.after_commit)
    session = SessionId("session")
    operation = RunExecution(RunId("run"))

    with pytest.raises(RuntimeError, match="roll back"):
        async with db.transaction_scope():
            await queue.enqueue(session, operation)
            assert not jobs.list(session)
            raise RuntimeError("roll back")
    assert not jobs.list(session)

    async with db.transaction_scope():
        await queue.enqueue(session, operation)
        await queue.enqueue(session, operation)
        assert not jobs.list(session)
    [job] = jobs.list(session)
    assert job.status == "queued"

    with pytest.raises(RuntimeError, match="roll back"):
        async with db.transaction_scope():
            await queue.cancel(session, operation)
            raise RuntimeError("roll back")
    assert jobs.get(job.id).status == "queued"
    async with db.transaction_scope():
        await queue.cancel(session, operation)
        assert jobs.get(job.id).status == "queued"
    assert jobs.get(job.id).status == "cancelled"


async def test_session_job_queue_preserves_transaction_order(tmp_path: Path) -> None:
    import asyncio

    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    jobs = SessionJobService(InMemorySessionJobRepository())
    queue = InMemorySessionJobQueue(jobs, db.after_commit)
    session = SessionId("session")
    first = RunExecution(RunId("first"))
    second = RunExecution(RunId("second"))
    staged, release = asyncio.Event(), asyncio.Event()

    async def register_first() -> None:
        async with db.transaction_scope():
            await queue.enqueue(session, first)
            staged.set()
            await release.wait()

    async def register_second() -> None:
        async with db.transaction_scope():
            await queue.enqueue(session, second)

    first_task = asyncio.create_task(register_first())
    try:
        await asyncio.wait_for(staged.wait(), timeout=5)
        second_task = asyncio.create_task(register_second())
        release.set()
        await asyncio.gather(first_task, second_task)
    finally:
        release.set()
        await first_task
    assert [job.operation for job in jobs.list(session)] == [first, second]


async def test_committed_job_registration_survives_request_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    from sqlalchemy.ext.asyncio import AsyncConnection

    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    jobs = SessionJobService(InMemorySessionJobRepository())
    queue = InMemorySessionJobQueue(jobs, db.after_commit)
    session = SessionId("session")
    operation = RunExecution(RunId("run"))
    committed, release = asyncio.Event(), asyncio.Event()
    original_commit = AsyncConnection.commit

    async def delayed_commit(connection: AsyncConnection) -> None:
        await original_commit(connection)
        committed.set()
        await release.wait()

    monkeypatch.setattr(AsyncConnection, "commit", delayed_commit)

    async def submit() -> None:
        async with db.transaction_scope():
            await queue.enqueue(session, operation)

    task = asyncio.create_task(submit())
    try:
        await asyncio.wait_for(committed.wait(), timeout=5)
        task.cancel()
        assert not jobs.list()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert [job.operation for job in jobs.list()] == [operation]
    finally:
        release.set()
        await asyncio.gather(task, return_exceptions=True)


async def test_transaction_runner_retries_only_contention(tmp_path: Path) -> None:
    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    from sqlalchemy.exc import OperationalError

    runner = SqliteTransactionRunner(SqliteTransactionScope(db))
    attempts = 0

    async def busy_once() -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            error = sqlite3.OperationalError("database is locked")
            error.sqlite_errorcode = sqlite3.SQLITE_LOCKED
            raise OperationalError(None, None, error)
        return "done"

    assert await runner.run(busy_once) == "done"
    assert attempts == 2
    attempts = 0

    async def invalid() -> None:
        nonlocal attempts
        attempts += 1
        raise sqlite3.IntegrityError("invalid state")

    with pytest.raises(sqlite3.IntegrityError):
        await runner.run(invalid)
    assert attempts == 1

    async def still_busy() -> None:
        error = sqlite3.OperationalError("database is busy")
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
        raise error

    with pytest.raises(sqlite3.OperationalError, match="busy"):
        await runner.run(still_busy)

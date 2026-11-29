from pathlib import Path

import pytest
from xi_core.domain.environment import (
    Environment,
    EnvironmentId,
    EnvironmentSpec,
    RepositorySource,
)
from xi_core.infrastructure.sqlite import SqliteDatabase, SqliteEnvironments


async def test_transaction_scope_commits_and_rolls_back(tmp_path: Path) -> None:
    db = SqliteDatabase(tmp_path / "xi.sqlite3")
    await db.initialize()
    repository = SqliteEnvironments(db)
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
            raise RuntimeError("cancel write")

    assert await repository.list() == [first]
    with pytest.raises(RuntimeError, match="require a transaction scope"):
        await repository.save(second)


async def test_background_task_has_its_own_transaction_after_parent_rollback(
    tmp_path: Path,
) -> None:
    import asyncio

    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    repository = SqliteEnvironments(db)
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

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

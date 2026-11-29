import asyncio
from collections.abc import Collection
from functools import partial
from pathlib import Path

import pytest
from xi_core.application.run import (
    RecoverInterruptedRuns,
    RunToolLifecycle,
    ToolExecutions,
)
from xi_core.domain.environment import (
    Environment,
    EnvironmentId,
    EnvironmentSpec,
    RepositorySource,
)
from xi_core.domain.exceptions import ConflictError
from xi_core.domain.run import (
    Instruction,
    InstructionId,
    Run,
    RunId,
    ToolAccess,
    ToolExecutionId,
)
from xi_core.domain.session import Session, SessionId
from xi_core.infrastructure.runtime import AsyncToolTasks
from xi_core.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironments,
    SqliteRuns,
    SqliteSessions,
    SqliteTransactionScope,
    record_observation,
)


@pytest.fixture
async def database(tmp_path: Path) -> SqliteDatabase:
    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    env = Environment(
        EnvironmentId("env"),
        EnvironmentSpec("Test", "python:3.11", (RepositorySource("test/repo"),)),
    )
    session = Session(SessionId("session"), env.id, env.spec, "Test", "now")
    run = Run.queue(
        RunId("run"), session.id, Instruction(InstructionId("initial"), "Test", "now")
    ).start()
    async with db.transaction_scope():
        await SqliteEnvironments(db).save(env)
        await SqliteSessions(db).add(session)
        await SqliteRuns(db).add(run)
        await SqliteSessions(db).save(session.reserve_workspace(run.id))
    return db


def lifecycle(db: SqliteDatabase) -> RunToolLifecycle:
    return RunToolLifecycle(
        SqliteRuns(db), SqliteTransactionScope(db), partial(record_observation, db)
    )


async def test_wait_and_close_follow_the_persisted_tool_state(
    database: SqliteDatabase,
) -> None:
    owner = RunId("run")
    waiting_for_both = asyncio.Event()

    class Tasks(AsyncToolTasks):
        async def wait_first(
            self, ids: Collection[ToolExecutionId], timeout: float | None
        ) -> bool:
            if len(ids) == 2:
                waiting_for_both.set()
            return await super().wait_first(ids, timeout)

    tools = ToolExecutions(owner, lifecycle(database), Tasks())
    slow, fast = asyncio.Event(), asyncio.Event()
    await tools.submit("one", "read_file", "{}", slow.wait)
    await tools.submit("two", "web_search", "{}", fast.wait)
    selected = asyncio.create_task(tools.wait(["one", "one"], None))
    next_completion = asyncio.create_task(tools.wait(None, None))
    await asyncio.wait_for(waiting_for_both.wait(), 5)
    fast.set()
    async with asyncio.timeout(5):
        statuses = await next_completion
        assert any(
            e["execution_id"] == "two" and e["status"] == "completed" for e in statuses
        )
        assert not selected.done()
        slow.set()
        assert await selected == [
            {"execution_id": "one", "tool": "read_file", "status": "completed"}
        ]
    assert await tools.wait(None, None) == []
    with pytest.raises(ConflictError, match="Unknown"):
        await tools.wait(["missing"], 0)
    pending = await tools.submit("three", "shell", "{}", asyncio.Event().wait)
    await tools.close()
    with pytest.raises(asyncio.CancelledError):
        await pending
    run = await lifecycle(database).read(owner)
    assert [e.state for e in run.tools] == ["completed", "completed", "cancelled"]


async def test_restart_settles_unfinished_calls_and_preserves_results(
    database: SqliteDatabase, tmp_path: Path
) -> None:
    owner = RunId("run")
    first, second, third = (
        ToolExecutionId(owner, key) for key in ("first", "second", "third")
    )
    tools = lifecycle(database)
    for id in (first, second, third):
        await tools.accept(id, "shell", "{}", ToolAccess.EXCLUSIVE_WORKSPACE)
    await tools.admit(first)
    await tools.settle(first, "completed", "kept output")
    await tools.admit(second)
    assert await tools.admit(third) == second
    await tools.progress(second, {"stdout": "working"})
    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    recover = RecoverInterruptedRuns(
        SqliteSessions(db),
        SqliteRuns(db),
        SqliteTransactionScope(db),
        partial(record_observation, db),
    )
    await recover.execute()
    await recover.execute()
    recovered = await lifecycle(db).read(owner)
    assert recovered.status == "interrupted" and not recovered.pending_tools()
    assert [t.state for t in recovered.tools] == [
        "completed",
        "interrupted",
        "interrupted",
    ]
    async with db.connection() as connection:
        rows = await connection.execute_fetchall(
            "SELECT tool_call_id,kind,detail FROM run_events WHERE kind IN ('tool_result','tool_error','tool_progress') ORDER BY id"
        )
    assert [tuple(row) for row in rows] == [
        ("first", "tool_result", "kept output"),
        ("second", "tool_error", "Tool execution was interrupted."),
        ("third", "tool_error", "Tool execution was interrupted."),
    ]


async def test_outcome_and_history_commit_together(database: SqliteDatabase) -> None:
    from xi_core.application.run import RunObservation

    id = ToolExecutionId(RunId("run"), "edit")
    tools = lifecycle(database)
    await tools.accept(id, "apply_patch", "{}", ToolAccess.EXCLUSIVE_WORKSPACE)
    await tools.admit(id)

    async def broken_projection(event: RunObservation) -> None:
        await record_observation(database, event)
        raise RuntimeError("write failed")

    broken = RunToolLifecycle(
        SqliteRuns(database), SqliteTransactionScope(database), broken_projection
    )
    with pytest.raises(RuntimeError, match="write failed"):
        await broken.settle(id, "completed", "applied")
    assert (await tools.read(id.run_id)).tool(id).state == "running"
    await tools.settle(id, "completed", "applied")
    with pytest.raises(ConflictError):
        await tools.settle(id, "failed", "late error")
    async with database.connection() as connection:
        rows = await connection.execute_fetchall(
            "SELECT kind,detail FROM run_events WHERE kind IN ('tool_result','tool_error')"
        )
    assert [tuple(row) for row in rows] == [("tool_result", "applied")]


async def test_scope_joins_work_and_finish_releases_the_workspace_only_afterwards(
    database: SqliteDatabase,
) -> None:
    from xi_core.application.run import FinishRun

    owner = RunId("run")
    returned, release = asyncio.Event(), asyncio.Event()
    finish = FinishRun(
        SqliteSessions(database),
        SqliteRuns(database),
        SqliteTransactionScope(database),
        partial(record_observation, database),
    )

    async def inference() -> None:
        async with ToolExecutions(
            owner, lifecycle(database), AsyncToolTasks()
        ) as tools:
            await tools.submit("test", "shell", "{}", release.wait)
            returned.set()

    async with asyncio.timeout(5):
        task = asyncio.create_task(inference())
        try:
            await returned.wait()
            with pytest.raises(ConflictError, match="pending"):
                await finish.execute(owner, "completed", "Done")
            session = await SqliteSessions(database).get(SessionId("session"))
            assert session and session.active_run_id == owner and not task.done()
        finally:
            release.set()
            await task
    await finish.execute(owner, "completed", "Done")
    session = await SqliteSessions(database).get(SessionId("session"))
    assert session and session.active_run_id is None
    assert (await lifecycle(database).read(owner)).tools[0].state == "completed"

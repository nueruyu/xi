import asyncio
import sqlite3
from functools import partial
from pathlib import Path

import pytest
from xi_core.application.run import (
    FinishRun,
    RecoverInterruptedRuns,
    RunObservation,
    ToolExecutionService,
    ToolOperation,
    ToolOutputPreview,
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
    ToolSettlement,
)
from xi_core.domain.session import Session, SessionId
from xi_core.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironments,
    SqliteRunQueryService,
    SqliteRuns,
    SqliteSessions,
    SqliteTransactionScope,
    record_observation,
)

shell = ToolOperation("shell", ToolAccess.EXCLUSIVE_WORKSPACE)
apply_patch = ToolOperation("apply_patch", ToolAccess.EXCLUSIVE_WORKSPACE)
read_file = ToolOperation("read_file", ToolAccess.INDEPENDENT)
web_search = ToolOperation("web_search", ToolAccess.INDEPENDENT)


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


def open_tools(db: SqliteDatabase):
    return ToolExecutionService.open(
        RunId("run"),
        SqliteRuns(db),
        SqliteTransactionScope(db),
        partial(record_observation, db),
        SqliteRunQueryService(db).tool_executions,
    )


async def read_run(db: SqliteDatabase) -> Run:
    run = await SqliteRuns(db).get(RunId("run"))
    assert run is not None
    return run


@pytest.fixture(autouse=True)
def yield_immediately(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "xi_core.application.run._tool_execution_service._INITIAL_WAIT_SECONDS", 0
    )


async def test_wait_for_any_selected_execution(database: SqliteDatabase) -> None:
    slow, fast = asyncio.Event(), asyncio.Event()
    async with asyncio.timeout(5), open_tools(database) as tools:
        await tools.submit("one", read_file, "{}", slow.wait)
        await tools.submit("two", web_search, "{}", fast.wait)
        assert [r.id.call_id for r in await tools.wait_for_any(None, 0)] == [
            "one",
            "two",
        ]
        assert await tools.wait_for_any([], None) == []
        for invalid in (-1.0, float("inf"), float("nan")):
            with pytest.raises(ValueError, match="finite and nonnegative"):
                await tools.wait_for_any([], invalid)
        timed = await tools.wait_for_any(["two", "one", "two"], 0.001)
        assert [r.id.call_id for r in timed] == ["two", "one"]
        assert all(r.pending for r in timed)
        selected = asyncio.create_task(tools.wait_for_any(["one", "one"], None))
        next_completion = asyncio.create_task(tools.wait_for_any(["one", "two"], None))
        fast.set()
        statuses = await next_completion
        assert statuses[1].state == "completed" and not selected.done()
        slow.set()
        [completed] = await selected
        assert (completed.id.call_id, completed.name, completed.state) == (
            "one",
            "read_file",
            "completed",
        )
        assert await tools.wait_for_any(None, None) == []
        with pytest.raises(ConflictError, match="Unknown"):
            await tools.wait_for_any(["missing"], 0)


async def test_scope_failure_cancels_work_and_rejects_late_submissions(
    database: SqliteDatabase,
) -> None:
    service: ToolExecutionService | None = None
    with pytest.raises(RuntimeError, match="inference failed"):
        async with open_tools(database) as tools:
            service = tools
            await tools.submit("three", shell, "{}", asyncio.Event().wait)
            raise RuntimeError("inference failed")
    assert service is not None
    with pytest.raises(ConflictError, match="closed"):
        await service.submit("late", shell, "{}", asyncio.Event().wait)
    with pytest.raises(ConflictError, match="No undelivered result"):
        await service.take_result("three")
    assert [e.state for e in (await read_run(database)).tools] == ["cancelled"]


async def test_restart_settles_unfinished_calls_and_preserves_results(
    database: SqliteDatabase, tmp_path: Path
) -> None:
    started, release = asyncio.Event(), asyncio.Event()

    async def slow_action() -> None:
        started.set()
        await release.wait()

    async def first_action() -> str:
        return "kept output"

    # Capture exactly the SQLite state another worker sees after process loss.
    snapshot = tmp_path / "reopened.sqlite3"
    async with asyncio.timeout(5), open_tools(database) as tools:
        await tools.submit("first", shell, "{}", first_action)
        assert await tools.take_result("first") == "kept output"
        await tools.submit("second", shell, "{}", slow_action)
        await started.wait()
        await tools.report_progress("second", ToolOutputPreview(stdout="working"))
        await tools.submit("third", shell, "{}", first_action)
        try:
            with (
                sqlite3.connect(tmp_path / "state.sqlite3") as live,
                sqlite3.connect(snapshot) as backup,
            ):
                live.backup(backup)
        finally:
            release.set()
    db = SqliteDatabase(snapshot)
    await db.initialize()
    assert [t.state for t in (await read_run(db)).tools] == [
        "completed",
        "running",
        "queued",
    ]
    recover = RecoverInterruptedRuns(
        SqliteSessions(db),
        SqliteRuns(db),
        SqliteTransactionScope(db),
        partial(record_observation, db),
    )
    await recover.execute()
    await recover.execute()
    recovered = await read_run(db)
    assert recovered.status == "interrupted" and not recovered.pending_tools()
    assert [t.state for t in recovered.tools] == [
        "completed",
        "interrupted",
        "interrupted",
    ]
    async with db.connection() as connection:
        rows = await connection.execute_fetchall(
            "SELECT tool_call_id,kind,detail FROM run_events WHERE kind IN ('tool_result','tool_error','tool_cancelled','tool_interrupted','tool_progress') ORDER BY id"
        )
    assert [tuple(row) for row in rows] == [
        ("first", "tool_result", "kept output"),
        ("second", "tool_interrupted", "Tool execution was interrupted."),
        ("third", "tool_interrupted", "Tool execution was interrupted."),
    ]


async def test_outcome_and_history_commit_together(database: SqliteDatabase) -> None:
    async def broken_projection(event: RunObservation) -> None:
        await record_observation(database, event)
        if isinstance(event.observed, ToolSettlement):
            raise RuntimeError("write failed")

    async def action() -> str:
        return "applied"

    with pytest.raises(RuntimeError, match="write failed"):
        async with ToolExecutionService.open(
            RunId("run"),
            SqliteRuns(database),
            SqliteTransactionScope(database),
            broken_projection,
            SqliteRunQueryService(database).tool_executions,
        ) as tools:
            await tools.submit("edit", apply_patch, "{}", action)
            await tools.take_result("edit")
    assert (await read_run(database)).tools[0].state == "running"
    await RecoverInterruptedRuns(
        SqliteSessions(database),
        SqliteRuns(database),
        SqliteTransactionScope(database),
        partial(record_observation, database),
    ).execute()
    async with database.connection() as connection:
        rows = await connection.execute_fetchall(
            "SELECT kind,detail FROM run_events WHERE kind IN ('tool_result','tool_error','tool_cancelled','tool_interrupted')"
        )
    assert [tuple(row) for row in rows] == [
        ("tool_interrupted", "Tool execution was interrupted.")
    ]


async def test_scope_joins_work_and_finish_releases_the_workspace_only_afterwards(
    database: SqliteDatabase,
) -> None:
    owner = RunId("run")
    returned, release = asyncio.Event(), asyncio.Event()
    finish = FinishRun(
        SqliteSessions(database),
        SqliteRuns(database),
        SqliteTransactionScope(database),
        partial(record_observation, database),
    )

    async def inference() -> None:
        async with open_tools(database) as tools:
            await tools.submit("test", shell, "{}", release.wait)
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
    assert (await read_run(database)).tools[0].state == "completed"


@pytest.mark.parametrize("failed", [False, True])
async def test_cancel_during_outcome_commit_preserves_the_finished_action(
    database: SqliteDatabase, failed: bool
) -> None:

    writing, release = asyncio.Event(), asyncio.Event()

    async def pause_outcome(event: RunObservation) -> None:
        if isinstance(event.observed, ToolSettlement):
            writing.set()
            await release.wait()
        await record_observation(database, event)

    async def action() -> str:
        if failed:
            raise ValueError("action failed")
        return "action completed"

    async def inference() -> None:
        async with ToolExecutionService.open(
            RunId("run"),
            SqliteRuns(database),
            SqliteTransactionScope(database),
            pause_outcome,
            SqliteRunQueryService(database).tool_executions,
        ) as tools:
            await tools.submit("edit", apply_patch, "{}", action)
            await tools.take_result("edit")

    async with asyncio.timeout(5):
        owner = asyncio.create_task(inference())
        await writing.wait()
        owner.cancel()
        await asyncio.sleep(0)
        owner.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await owner
    assert (await read_run(database)).tools[0].state == (
        "failed" if failed else "completed"
    )
    async with database.connection() as connection:
        rows = await connection.execute_fetchall(
            "SELECT kind,detail FROM run_events WHERE tool_call_id='edit' ORDER BY id"
        )
    assert [tuple(row) for row in rows] == [
        ("tool_call", "{}"),
        ("tool_started", None),
        ("tool_error", "action failed")
        if failed
        else ("tool_result", "action completed"),
    ]


async def test_cancel_after_acceptance_commit_never_starts_or_strands_the_tool(
    database: SqliteDatabase,
) -> None:
    from collections.abc import AsyncGenerator
    from contextlib import asynccontextmanager

    from xi_core.application import TransactionScope

    committed, release, invoked = asyncio.Event(), asyncio.Event(), asyncio.Event()

    class PauseAfterFirstCommit(TransactionScope):
        @asynccontextmanager
        async def __call__(self) -> AsyncGenerator[None]:
            async with database.transaction_scope():
                yield
            if not committed.is_set():
                committed.set()
                await release.wait()

    async def action() -> None:
        invoked.set()

    async with (
        asyncio.timeout(5),
        ToolExecutionService.open(
            RunId("run"),
            SqliteRuns(database),
            PauseAfterFirstCommit(),
            partial(record_observation, database),
            SqliteRunQueryService(database).tool_executions,
        ) as service,
    ):
        registration = asyncio.create_task(
            service.submit("edit", apply_patch, "{}", action)
        )
        await committed.wait()
        registration.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await registration
        assert not invoked.is_set()
        [cancelled] = await service.wait_for_any(["edit"], 0)
        assert cancelled.state == "cancelled"


async def test_history_formatting_failure_preserves_a_successful_action(
    database: SqliteDatabase,
) -> None:
    result = object()
    calls = 0

    async def apply() -> object:
        nonlocal calls
        calls += 1
        return result

    def describe(_: object) -> str:
        raise ValueError("unrepresentable value")

    async with open_tools(database) as service:
        await service.submit("edit", apply_patch, "{}", apply, describe_result=describe)
        assert await service.take_result("edit") is result
    assert calls == 1 and (await read_run(database)).tools[0].state == "completed"
    async with database.connection() as connection:
        rows = await connection.execute_fetchall(
            "SELECT kind,detail FROM run_events WHERE tool_call_id='edit' ORDER BY id"
        )
    assert [tuple(row) for row in rows] == [
        ("tool_call", "{}"),
        ("tool_started", None),
        ("tool_result", "Tool completed. Result details were unavailable."),
    ]


async def test_cancelling_the_result_waiter_keeps_the_execution_and_its_result(
    database: SqliteDatabase,
) -> None:
    started, release = asyncio.Event(), asyncio.Event()

    async def action() -> str:
        started.set()
        await release.wait()
        return "finished once"

    async with asyncio.timeout(5), open_tools(database) as tools:
        submission = await tools.submit("slow", shell, "{}", action)
        assert submission.pending
        await started.wait()
        waiter = asyncio.create_task(tools.take_result("slow"))
        await asyncio.sleep(0)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        [execution] = await tools.wait_for_any(["slow"], 0)
        assert execution.state == "running"
        release.set()
        assert await tools.take_result("slow") == "finished once"
        with pytest.raises(ConflictError, match="No undelivered result"):
            await tools.take_result("slow")


async def test_old_aggregate_cannot_erase_progress_or_reopen_a_finished_tool(
    database: SqliteDatabase,
) -> None:
    release, started = asyncio.Event(), asyncio.Event()

    async def action() -> None:
        started.set()
        await release.wait()

    runs = SqliteRuns(database)
    async with asyncio.timeout(5), open_tools(database) as tools:
        await tools.submit("slow", shell, "{}", action)
        await started.wait()
        await tools.report_progress("slow", ToolOutputPreview(stdout="first"))
        stale = await read_run(database)
        await tools.report_progress(
            "slow", ToolOutputPreview(stdout="latest", stderr="")
        )
        async with database.transaction_scope():
            await runs.save(stale)
        [running] = await tools.wait_for_any(["slow"], 0)
        assert running.preview == ToolOutputPreview(stdout="latest", stderr="")
        release.set()
        await tools.take_result("slow")
        async with database.transaction_scope():
            await runs.save(stale)
        with pytest.raises(ConflictError, match="running"):
            await tools.report_progress("slow", ToolOutputPreview(stdout="late"))
        [finished] = await tools.wait_for_any(["slow"], 0)
        assert finished.state == "completed" and finished.preview is None


async def test_upgrade_preserves_latest_running_preview_and_event_cursor(
    database: SqliteDatabase,
) -> None:
    async with database.transaction_scope(), database.write_connection() as conn:
        await conn.execute("ALTER TABLE run_tool_executions ADD COLUMN preview TEXT")
        await conn.executemany(
            """INSERT INTO run_tool_executions (run_id,call_id,name,access,position,state,preview)
               VALUES ('run',?,'shell','exclusive_workspace',?,?,?)""",
            [
                ("old", 0, "running", '{"stdout":"old snapshot"}'),
                ("live", 1, "running", '{"stdout":"older copy"}'),
                ("done", 2, "completed", '{"stdout":"stale"}'),
            ],
        )
        cursor = await conn.execute(
            """INSERT INTO run_events(run_id,kind,text,tool_call_id,detail)
               VALUES ('run','tool_progress','shell','live','{"stdout":"event"}')"""
        )
        event_id = cursor.lastrowid
        assert event_id is not None

    await database.initialize()
    await database.initialize()

    reads = SqliteRunQueryService(database)
    views = await reads.tool_executions(RunId("run"), None)
    assert [(v.id.call_id, v.preview) for v in views] == [
        ("old", ToolOutputPreview(stdout="old snapshot")),
        ("live", ToolOutputPreview(stdout="event")),
    ]
    async with database.connection() as conn:
        rows = await conn.execute_fetchall(
            "SELECT id, tool_call_id FROM run_events WHERE kind='tool_progress' ORDER BY id"
        )
        assert [tuple(r) for r in rows] == [(event_id, "live"), (event_id + 1, "old")]


async def test_sdk_alias_waits_for_the_same_workspace_writer(
    database: SqliteDatabase,
) -> None:
    from pydantic_ai import Agent
    from pydantic_ai.messages import (
        ModelMessage,
        ModelRequest,
        ModelResponse,
        TextPart,
        ToolCallPart,
        ToolReturnPart,
    )
    from pydantic_ai.models.function import AgentInfo, FunctionModel
    from xi_core.application.run import ToolCatalog
    from xi_core.infrastructure.pydantic_agent._tool_execution import (
        TimedToolExecution,
        function_toolset,
    )

    entered, release = asyncio.Event(), asyncio.Event()
    order: list[str] = []

    async def write(label: str) -> str:
        order.append(label)
        if label == "first":
            entered.set()
            await release.wait()
        return label

    catalog = ToolCatalog()
    catalog.register("apply_patch", write, access=ToolAccess.EXCLUSIVE_WORKSPACE)
    tools = function_toolset(catalog)
    renamed = tools.renamed({"edit": "apply_patch"})

    async def model(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert {tool.name for tool in info.function_tools} == {"edit", "apply_patch"}
        replies = [
            part
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart)
        ]
        if not replies:
            return ModelResponse(
                parts=[ToolCallPart("apply_patch", {"label": "first"}, "first")]
            )
        if len(replies) == 1:
            await entered.wait()
            return ModelResponse(
                parts=[ToolCallPart("edit", {"label": "second"}, "second")]
            )
        if not release.is_set():
            assert replies[1].content == {
                "execution_id": "second",
                "tool": "apply_patch",
                "status": "queued",
            }
            assert order == ["first"]
            release.set()
        return ModelResponse(parts=[TextPart("Done")])

    async with asyncio.timeout(5), open_tools(database) as service:
        agent = Agent(
            FunctionModel(model),
            toolsets=[tools, renamed],
            capabilities=[
                TimedToolExecution(executions=service, accepted=set(), tools="all")
            ],
        )
        try:
            await agent.run("Run the edit")
        finally:
            release.set()

    assert order == ["first", "second"]
    assert [
        (tool.name, tool.access, tool.state)
        for tool in (await read_run(database)).tools
    ] == [
        ("apply_patch", ToolAccess.EXCLUSIVE_WORKSPACE, "completed"),
        ("apply_patch", ToolAccess.EXCLUSIVE_WORKSPACE, "completed"),
    ]

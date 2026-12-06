import asyncio
import sqlite3
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager, nullcontext
from functools import partial
from pathlib import Path

import pytest
from agent_context import ContextBudget
from xi.application import TransactionScope
from xi.application.run import (
    CodingAgent,
    ExecuteRun,
    InferenceRequest,
    RecordObservation,
    RecoverInterruptedRuns,
    RunObservation,
    ToolFinished,
)
from xi.application.session_job import SessionJobService
from xi.application.tool_execution import (
    ListToolExecutions,
    ReportToolProgress,
    SubmitToolExecution,
    ToolRegistration,
    WaitForToolExecutions,
)
from xi.domain.environment import (
    Environment,
    EnvironmentId,
    EnvironmentSpec,
    RepositorySource,
)
from xi.domain.exceptions import ConflictError
from xi.domain.run import Instruction, InstructionId, Run, RunId
from xi.domain.session import Session, SessionId
from xi.domain.tool_execution import ProcessOutput, ToolConcurrency, ToolExecutionId
from xi.infrastructure.agent_context import AgentContextService
from xi.infrastructure.runtime import (
    InMemorySessionJobQueue,
    InMemorySessionJobRepository,
    InMemoryToolExecutionRepository,
)
from xi.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironments,
    SqliteRunHistory,
    SqliteRunQueryService,
    SqliteRuns,
    SqliteSessions,
    SqliteTransactionRunner,
    SqliteTransactionScope,
    record_observation,
)
from xi.infrastructure.tool_execution import (
    AsyncioToolExecutionRuntime,
    RunHistoryToolExecutionRecorder,
    ToolExecutionScope,
)
from xi.infrastructure.tool_output import FileToolOutputStore

owner = RunId("run")
shell = ToolRegistration("shell", ToolConcurrency.EXCLUSIVE_WORKSPACE)
apply_patch = ToolRegistration("apply_patch", ToolConcurrency.EXCLUSIVE_WORKSPACE)
read_file = ToolRegistration("read_file", ToolConcurrency.INDEPENDENT)
web_search = ToolRegistration("web_search", ToolConcurrency.INDEPENDENT)


async def add_run(
    db: SqliteDatabase, run_id: RunId, session_id: SessionId, *, running: bool = True
) -> None:
    spec = EnvironmentSpec("Test", "python:3.11", (RepositorySource("test/repo"),))
    session = Session(session_id, EnvironmentId("env"), spec, "Test", "now")
    run = Run.queue(
        run_id,
        session_id,
        Instruction(InstructionId(f"in-{run_id.value}"), "Test", "now"),
    )
    if running:
        run = run.start()
    async with db.transaction_scope():
        await SqliteEnvironments(db).save(Environment(session.environment_id, spec))
        await SqliteSessions(db).add(session)
        await SqliteRuns(db).add(run)
        if running:
            await SqliteSessions(db).save(session.reserve_workspace(run_id))


@pytest.fixture
async def database(tmp_path: Path) -> SqliteDatabase:
    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    await add_run(db, owner, SessionId("session"))
    return db


class ToolFixture:
    def __init__(
        self,
        db: SqliteDatabase,
        record: RecordObservation | None = None,
        transaction: TransactionScope | None = None,
    ) -> None:
        repository = InMemoryToolExecutionRepository()
        self.tasks = AsyncioToolExecutionRuntime(repository)
        recorder = RunHistoryToolExecutionRecorder(
            repository,
            transaction or SqliteTransactionScope(db),
            record or partial(record_observation, db),
            SqliteRuns(db),
        )
        self.submit = SubmitToolExecution(repository, self.tasks, recorder)
        self.wait = WaitForToolExecutions(self.tasks, repository)
        self.listing = ListToolExecutions(self.tasks, repository)
        self.progress = ReportToolProgress(self.tasks, recorder)
        self.scope = ToolExecutionScope(repository, self.tasks, recorder)


class PauseNextCommit(TransactionScope):
    def __init__(self, db: SqliteDatabase) -> None:
        self.db = db
        self.pause = False
        self.committed = asyncio.Event()
        self.resume = asyncio.Event()

    @asynccontextmanager
    async def __call__(self) -> AsyncGenerator[None]:
        async with self.db.transaction_scope():
            yield
        if self.pause:
            self.pause = False
            self.committed.set()
            await self.resume.wait()


@pytest.fixture
async def tools(database: SqliteDatabase) -> AsyncGenerator[ToolFixture]:
    fixture = ToolFixture(database)
    async with fixture.scope.open(owner):
        yield fixture


def recovery(db: SqliteDatabase) -> RecoverInterruptedRuns:
    return RecoverInterruptedRuns(
        SqliteSessions(db),
        SqliteRuns(db),
        SqliteTransactionScope(db),
        partial(record_observation, db),
        SqliteRunQueryService(db).unfinished_tool_calls,
    )


async def tool_events(
    db: SqliteDatabase, run_id: RunId = owner
) -> list[tuple[str, str, str | None]]:
    async with db.connection() as connection:
        rows = await connection.execute_fetchall(
            """SELECT tool_call_id, kind, detail FROM run_events
               WHERE run_id = ? AND tool_call_id IS NOT NULL ORDER BY id""",
            (run_id.value,),
        )
    return [(row["tool_call_id"], row["kind"], row["detail"]) for row in rows]


@pytest.fixture(autouse=True)
def yield_immediately(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "xi.application.tool_execution._use_cases.submit_tool_execution._INITIAL_WAIT_SECONDS",
        0,
    )


async def test_wait_for_any_selected_execution(tools: ToolFixture) -> None:
    slow, fast = asyncio.Event(), asyncio.Event()
    entered: dict[asyncio.Event, ToolExecutionId] = {}
    both_entered = asyncio.Event()

    async def wait(event: asyncio.Event, execution_id: ToolExecutionId) -> bool:
        entered[event] = execution_id
        if slow in entered and fast in entered:
            both_entered.set()
        return await event.wait()

    async with asyncio.timeout(5):
        one = await tools.submit.execute(
            owner, "one", read_file, "{}", partial(wait, slow)
        )
        two = await tools.submit.execute(
            owner, "two", web_search, "{}", partial(wait, fast)
        )
        assert len({one.id.value, two.id.value, "one", "two"}) == 4
        assert [r.id for r in await tools.wait.execute(owner, None, 0)] == [
            one.id,
            two.id,
        ]
        assert await tools.wait.execute(owner, [], None) == []
        for invalid in (-1.0, float("inf"), float("nan")):
            with pytest.raises(ValueError, match="finite and nonnegative"):
                await tools.wait.execute(owner, [], invalid)
        ids = [two.id.value, one.id.value, two.id.value]
        timed = await tools.wait.execute(owner, ids, 0.001)
        assert [r.id for r in timed] == [two.id, one.id]
        assert all(r.pending for r in timed)
        await both_entered.wait()
        assert entered == {slow: one.id, fast: two.id}
        selected = asyncio.create_task(tools.wait.execute(owner, [one.id.value], None))
        next_completion = asyncio.create_task(tools.wait.execute(owner, ids, None))
        fast.set()
        statuses = await next_completion
        assert statuses[0].state == "completed" and not selected.done()
        slow.set()
        [completed] = await selected
        assert (completed.id, completed.name, completed.state) == (
            one.id,
            "read_file",
            "completed",
        )
        assert await tools.wait.execute(owner, None, None) == []
        with pytest.raises(ConflictError):
            await tools.wait.execute(owner, ["one"], 0)


async def test_stop_is_scoped_to_executions_launched_by_the_run(
    database: SqliteDatabase,
) -> None:
    tools = ToolFixture(database)
    other = RunId("other")
    await add_run(database, other, SessionId("other-session"))
    entered, other_entered, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    queued_started = False

    async def block(_: ToolExecutionId) -> None:
        entered.set()
        await asyncio.Event().wait()

    async def queued_action(_: ToolExecutionId) -> None:
        nonlocal queued_started
        queued_started = True

    async def other_action(_: ToolExecutionId) -> str:
        other_entered.set()
        await release.wait()
        return "other run finished"

    async with asyncio.timeout(5), tools.scope.open(other):
        async with tools.scope.open(owner):
            first = await tools.submit.execute(owner, "shared-call", shell, "{}", block)
            await entered.wait()
            queued = await tools.submit.execute(
                owner, "queued", apply_patch, "{}", queued_action
            )
            second = await tools.submit.execute(
                other, "shared-call", shell, "{}", other_action
            )
            await other_entered.wait()
            assert first.id != second.id
            with pytest.raises(ConflictError):
                await tools.wait.execute(owner, [second.id.value], 0)
            with pytest.raises(ConflictError):
                await tools.submit.execute(
                    owner, "shared-call", read_file, "{}", queued_action
                )
            with pytest.raises(ConflictError, match="already has"):
                async with tools.scope.open(owner):
                    pytest.fail("A second scope must not open.")
        assert not queued_started
        for tool in (first, queued):
            with pytest.raises(ConflictError):
                await tools.tasks.take_result(tool.id)
        with pytest.raises(ConflictError, match="not accepting"):
            await tools.submit.execute(owner, "late", read_file, "{}", queued_action)
        [live] = await tools.listing.execute(other)
        assert live.id == second.id and live.state == "running"
        release.set()
        assert await tools.tasks.take_result(second.id) == "other run finished"

    assert sorted(
        call
        for call, kind, _ in await tool_events(database)
        if kind == "tool_cancelled"
    ) == ["queued", "shared-call"]


async def test_restart_settles_only_unfinished_calls(
    database: SqliteDatabase, tools: ToolFixture, tmp_path: Path
) -> None:
    started, release = asyncio.Event(), asyncio.Event()

    async def slow_action(_: ToolExecutionId) -> None:
        started.set()
        await release.wait()

    async def first_action(_: ToolExecutionId) -> str:
        return "kept output"

    snapshot = tmp_path / "reopened.sqlite3"
    async with asyncio.timeout(5):
        first = await tools.submit.execute(owner, "first", shell, "{}", first_action)
        assert await tools.tasks.take_result(first.id) == "kept output"
        second = await tools.submit.execute(owner, "second", shell, "{}", slow_action)
        await started.wait()
        await tools.progress.execute(owner, "second", ProcessOutput(stdout="working"))
        third = await tools.submit.execute(owner, "third", shell, "{}", first_action)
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
    query = SqliteRunQueryService(db)
    assert [
        (call.call_id, call.execution_id)
        for call in await query.unfinished_tool_calls(owner)
    ] == [("second", second.id), ("third", third.id)]
    recover = recovery(db)
    await recover.execute()
    await recover.execute()
    run = await SqliteRuns(db).get(owner)
    assert run is not None and run.status == "interrupted"
    assert await query.unfinished_tool_calls(owner) == []
    assert [
        row
        for row in await tool_events(db)
        if row[1] not in ("tool_call", "tool_started")
    ] == [
        ("first", "tool_result", "kept output"),
        ("second", "tool_interrupted", "Tool execution was interrupted."),
        ("third", "tool_interrupted", "Tool execution was interrupted."),
    ]


@pytest.mark.parametrize("restart", [False, True], ids=["cleanup", "restart"])
async def test_failed_history_write_leaves_the_call_recoverable(
    database: SqliteDatabase,
    restart: bool,
    tmp_path: Path,
) -> None:
    async def broken_projection(event: RunObservation) -> None:
        await record_observation(database, event)
        if (
            isinstance(event.observed, ToolFinished)
            and event.observed.outcome == "completed"
        ):
            raise RuntimeError("write failed")

    async def action(_: ToolExecutionId) -> str:
        return "applied"

    tools = ToolFixture(database, broken_projection)
    snapshot = tmp_path / "reopened.sqlite3"
    async with tools.scope.open(owner):
        edit = await tools.submit.execute(owner, "edit", apply_patch, "{}", action)
        with pytest.raises(RuntimeError, match="write failed"):
            await tools.tasks.take_result(edit.id)
        [unsettled] = await SqliteRunQueryService(database).unfinished_tool_calls(owner)
        assert unsettled.call_id == "edit" and unsettled.execution_id == edit.id
        if restart:
            with (
                sqlite3.connect(tmp_path / "state.sqlite3") as live,
                sqlite3.connect(snapshot) as backup,
            ):
                live.backup(backup)
    if restart:
        database = SqliteDatabase(snapshot)
        await database.initialize()
        await recovery(database).execute()
    assert await tool_events(database) == [
        ("edit", "tool_call", "{}"),
        ("edit", "tool_started", None),
        ("edit", "tool_interrupted", "Tool execution was interrupted."),
    ]


async def test_tool_scope_closes_before_workspace_and_releases_reservation(
    tmp_path: Path,
) -> None:
    database = SqliteDatabase(tmp_path / "state.sqlite3")
    await database.initialize()
    session_id = SessionId("session")
    await add_run(database, owner, session_id, running=False)
    tools = ToolFixture(database)
    entered, cleaning, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    closing, close_release = asyncio.Event(), asyncio.Event()
    late_started = asyncio.Event()

    async def work(_: ToolExecutionId) -> None:
        try:
            entered.set()
            await asyncio.Event().wait()
        finally:
            cleaning.set()
            await release.wait()

    async def late_work(_: ToolExecutionId) -> None:
        late_started.set()

    class CompletingAgent(CodingAgent):
        async def infer(self, request: InferenceRequest) -> str:
            await tools.submit.execute(request.run_id, "test", shell, "{}", work)
            await entered.wait()
            return "Done"

    @asynccontextmanager
    async def open_workspace(run_id: RunId, _: Session) -> AsyncGenerator[None]:
        with pytest.raises(ConflictError, match="not accepting"):
            await tools.submit.execute(run_id, "before", read_file, "{}", late_work)
        yield
        assert release.is_set()
        assert await tools.listing.execute(run_id) == []
        with pytest.raises(ConflictError, match="not accepting"):
            await tools.submit.execute(run_id, "closing", read_file, "{}", late_work)
        closing.set()
        await close_release.wait()

    sessions = SqliteSessions(database)
    execute = ExecuteRun(
        sessions,
        SqliteRuns(database),
        SqliteTransactionRunner(SqliteTransactionScope(database)),
        CompletingAgent(),
        open_workspace,
        lambda _session, _run: nullcontext(),
        tools.scope,
        InMemorySessionJobQueue(
            SessionJobService(InMemorySessionJobRepository()), database.after_commit
        ),
        AgentContextService(
            database,
            SqliteRunHistory(database, FileToolOutputStore(tmp_path / "outputs")),
            ContextBudget(32768),
        ),
    )
    async with asyncio.timeout(5):
        task = asyncio.create_task(execute.execute(session_id, owner))
        try:
            await cleaning.wait()
            session = await sessions.get(session_id)
            assert session and session.active_run_id == owner and not task.done()
            assert not closing.is_set()
            with pytest.raises(ConflictError, match="not accepting"):
                await tools.submit.execute(owner, "late", read_file, "{}", late_work)
            release.set()
            await closing.wait()
            session = await sessions.get(session_id)
            assert session and session.active_run_id == owner and not task.done()
        finally:
            release.set()
            close_release.set()
            result = await task
        assert result == "completed"
        assert not late_started.is_set()
    assert await execute.execute(session_id, owner) == "completed"
    session = await sessions.get(session_id)
    assert session and session.active_run_id is None
    assert await tool_events(database) == [
        ("test", "tool_call", "{}"),
        ("test", "tool_started", None),
        ("test", "tool_cancelled", "Tool execution was cancelled."),
    ]


@pytest.mark.parametrize("failed", [False, True])
async def test_stop_during_outcome_commit_preserves_the_finished_action(
    database: SqliteDatabase, failed: bool
) -> None:
    writing, release = asyncio.Event(), asyncio.Event()

    async def pause_outcome(event: RunObservation) -> None:
        if isinstance(event.observed, ToolFinished):
            writing.set()
            await release.wait()
        await record_observation(database, event)

    async def action(_: ToolExecutionId) -> str:
        if failed:
            raise ValueError("action failed")
        return "action completed"

    tools = ToolFixture(database, pause_outcome)
    async with asyncio.timeout(5), AsyncExitStack() as stack:
        await stack.enter_async_context(tools.scope.open(owner))
        await tools.submit.execute(owner, "edit", apply_patch, "{}", action)
        await writing.wait()
        stopper = asyncio.create_task(stack.aclose())
        try:
            await asyncio.sleep(0)
            assert not stopper.done()
        finally:
            release.set()
        await stopper
    assert await tool_events(database) == [
        ("edit", "tool_call", "{}"),
        ("edit", "tool_started", None),
        ("edit", "tool_error", "action failed")
        if failed
        else ("edit", "tool_result", "action completed"),
    ]


async def test_cancel_after_acceptance_commit_never_starts_or_strands_the_tool(
    database: SqliteDatabase,
) -> None:
    invoked = asyncio.Event()
    transaction = PauseNextCommit(database)
    transaction.pause = True

    async def action(_: ToolExecutionId) -> None:
        invoked.set()

    tools = ToolFixture(database, transaction=transaction)
    async with asyncio.timeout(5), tools.scope.open(owner):
        registration = asyncio.create_task(
            tools.submit.execute(owner, "edit", apply_patch, "{}", action)
        )
        await transaction.committed.wait()
        registration.cancel()
        transaction.resume.set()
        with pytest.raises(asyncio.CancelledError):
            await registration
        assert not invoked.is_set()
        assert await SqliteRunQueryService(database).unfinished_tool_calls(owner) == []
        assert await tool_events(database) == [
            ("edit", "tool_call", "{}"),
            ("edit", "tool_cancelled", "Tool execution was cancelled."),
        ]


async def test_history_formatting_failure_preserves_a_successful_action(
    database: SqliteDatabase, tools: ToolFixture
) -> None:
    result = object()
    calls = 0

    async def apply(_: ToolExecutionId) -> object:
        nonlocal calls
        calls += 1
        return result

    def describe(_: object) -> str:
        raise ValueError("unrepresentable value")

    edit = await tools.submit.execute(
        owner, "edit", apply_patch, "{}", apply, describe_result=describe
    )
    assert await tools.tasks.take_result(edit.id) is result
    [finished] = await tools.listing.execute(owner)
    assert calls == 1 and finished.state == "completed"
    assert (await tool_events(database))[-1] == (
        "edit",
        "tool_result",
        "Tool completed. Result details were unavailable.",
    )


async def test_cancelling_a_result_waiter_preserves_progress_and_delivery(
    database: SqliteDatabase, tools: ToolFixture
) -> None:
    started, release = asyncio.Event(), asyncio.Event()

    async def action(_: ToolExecutionId) -> str:
        started.set()
        await release.wait()
        return "finished once"

    async with asyncio.timeout(5):
        slow = await tools.submit.execute(owner, "slow", shell, "{}", action)
        assert slow.pending
        await started.wait()
        await tools.progress.execute(owner, "slow", ProcessOutput(stdout="first"))
        preview = ProcessOutput(stdout="latest", stderr="")
        await tools.progress.execute(owner, "slow", preview)
        waiter = asyncio.create_task(tools.tasks.take_result(slow.id))
        await asyncio.sleep(0)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        [running] = await tools.wait.execute(owner, [slow.id.value], 0)
        assert running.state == "running" and running.preview == preview
        release.set()
        assert await tools.tasks.take_result(slow.id) == "finished once"
        with pytest.raises(ConflictError):
            await tools.tasks.take_result(slow.id)
        with pytest.raises(ConflictError):
            await tools.progress.execute(owner, "slow", ProcessOutput(stdout="late"))
        [finished] = await tools.listing.execute(owner)
        assert finished.state == "completed" and finished.preview is None
        assert [kind for _, kind, _ in await tool_events(database)] == [
            "tool_call",
            "tool_started",
            "tool_result",
        ]


async def test_progress_commit_cannot_overwrite_a_concurrent_completion(
    database: SqliteDatabase,
) -> None:
    started, finish = asyncio.Event(), asyncio.Event()
    transaction = PauseNextCommit(database)

    async def action(_: ToolExecutionId) -> str:
        started.set()
        await finish.wait()
        return "done"

    tools = ToolFixture(database, transaction=transaction)
    async with asyncio.timeout(5), tools.scope.open(owner):
        tool = await tools.submit.execute(owner, "slow", shell, "{}", action)
        await started.wait()
        transaction.pause = True
        progress = asyncio.create_task(
            tools.progress.execute(owner, "slow", ProcessOutput(stdout="working"))
        )
        await transaction.committed.wait()
        result = asyncio.create_task(tools.tasks.take_result(tool.id))
        finish.set()
        try:
            # The result may wait for the progress transaction to fully exit.
            await asyncio.wait({result}, timeout=0.2)
        finally:
            transaction.resume.set()
        await progress
        assert await result == "done"
        [completed] = await tools.listing.execute(owner)
        assert completed.state == "completed" and completed.preview is None
        assert (await tool_events(database))[-1] == ("slow", "tool_result", "done")


async def test_sdk_alias_waits_for_the_same_workspace_writer(
    tools: ToolFixture,
) -> None:
    from pydantic_ai import Agent, FunctionToolset
    from pydantic_ai.messages import (
        ModelMessage,
        ModelRequest,
        ModelResponse,
        TextContent,
        TextPart,
        ToolCallPart,
        ToolReturnPart,
        UserPromptPart,
    )
    from pydantic_ai.models.function import AgentInfo, FunctionModel
    from xi.infrastructure.pydantic_agent._tool_execution import (
        TimedToolExecution,
        register_tool,
    )

    entered, release = asyncio.Event(), asyncio.Event()
    order: list[str] = []
    delivered: list[str] = []

    async def write(label: str) -> str:
        order.append(label)
        if label == "first":
            entered.set()
            await release.wait()
        return label

    toolset: FunctionToolset[object] = FunctionToolset()
    register_tool(
        toolset, "apply_patch", write, concurrency=ToolConcurrency.EXCLUSIVE_WORKSPACE
    )
    renamed = toolset.renamed({"edit": "apply_patch"})

    async def model(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        assert {tool.name for tool in info.function_tools} == {"edit", "apply_patch"}
        delivered[:] = [
            item.content
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, UserPromptPart) and not isinstance(part.content, str)
            for item in part.content
            if isinstance(item, TextContent)
        ]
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
            [_, queued] = await tools.listing.execute(owner)
            assert queued.id.value != "second"
            assert replies[1].content == {
                "execution_id": queued.id.value,
                "tool": "apply_patch",
                "status": "queued",
            }
            assert order == ["first"]
            release.set()
        return ModelResponse(parts=[TextPart("Done")])

    async with asyncio.timeout(5):
        agent = Agent(
            FunctionModel(model),
            toolsets=[toolset, renamed],
            capabilities=[
                TimedToolExecution(
                    run_id=owner,
                    submit=tools.submit,
                    tasks=tools.tasks,
                    accepted=set(),
                    tools="all",
                )
            ],
        )
        try:
            await agent.run("Run the edit")
        finally:
            release.set()

    assert order == ["first", "second"]
    assert [(tool.name, tool.state) for tool in await tools.listing.execute(owner)] == [
        ("apply_patch", "completed"),
        ("apply_patch", "completed"),
    ]
    for call_id in ("first", "second"):
        assert delivered.count(call_id) == 1
        assert f'tool_call_id="{call_id}"' in delivered[delivered.index(call_id) - 1]

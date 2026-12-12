import asyncio
import sqlite3
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, nullcontext
from functools import partial
from pathlib import Path

import pytest
from agent import Agent, AgentConfig
from agent._tools import ToolExecutionManager
from agent.exceptions import AgentCleanupError, AgentObservationError, ToolError
from agent_context import ContextBudget
from pydantic_ai.models.test import TestModel as AgentTestModel
from xi.application import TransactionScope
from xi.application.run import (
    AcknowledgeInstructionDelivery,
    ExecuteRun,
    ListPendingInstructions,
    RecordObservation,
    RecoverInterruptedRuns,
    RunObservation,
    ToolFinished,
)
from xi.application.session_job import SessionJobService
from xi.domain.environment import (
    Environment,
    EnvironmentId,
    EnvironmentSpec,
    RepositorySource,
)
from xi.domain.run import Instruction, InstructionId, Run, RunId
from xi.domain.session import Session, SessionId
from xi.domain.tool_execution import ToolExecutionId
from xi.infrastructure.agent_context import AgentContextService
from xi.infrastructure.coding_agent import XiAgentObserver, XiCodingAgent
from xi.infrastructure.runtime import (
    InMemorySessionJobQueue,
    InMemorySessionJobRepository,
)
from xi.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironmentRepository,
    SqliteHistoryRecorder,
    SqliteRunHistory,
    SqliteRunQueryService,
    SqliteRunRepository,
    SqliteSessionRepository,
    SqliteToolExecutionRepository,
    SqliteTransactionRunner,
    SqliteTransactionScope,
    record_observation,
)
from xi.infrastructure.tool_output import FileToolOutputStore
from xi_config import ModelProfile

owner = RunId("run")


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
        await SqliteEnvironmentRepository(db).save(
            Environment(session.environment_id, spec)
        )
        await SqliteSessionRepository(db).add(session)
        await SqliteRunRepository(db).add(run)
        if running:
            await SqliteSessionRepository(db).save(session.reserve_workspace(run_id))


@pytest.fixture
async def database(tmp_path: Path) -> SqliteDatabase:
    db = SqliteDatabase(tmp_path / "state.sqlite3")
    await db.initialize()
    await add_run(db, owner, SessionId("session"))
    return db


def manager_for(
    db: SqliteDatabase,
    run_id: RunId = owner,
    session_id: SessionId = SessionId("session"),
    *,
    record: RecordObservation | None = None,
    transaction: TransactionScope | None = None,
) -> ToolExecutionManager:
    transaction = transaction or SqliteTransactionScope(db)
    runs = SqliteRunRepository(db)
    return ToolExecutionManager(
        XiAgentObserver(
            run_id,
            session_id,
            runs,
            transaction,
            record or partial(record_observation, db),
            AcknowledgeInstructionDelivery(
                runs,
                transaction,
                SqliteSessionRepository(db),
                SqliteHistoryRecorder(db),
            ),
        )
    )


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
async def manager(database: SqliteDatabase) -> AsyncGenerator[ToolExecutionManager]:
    executions = manager_for(database)
    try:
        yield executions
    finally:
        await executions.close()


def recovery(db: SqliteDatabase) -> RecoverInterruptedRuns:
    return RecoverInterruptedRuns(
        SqliteSessionRepository(db),
        SqliteRunRepository(db),
        SqliteTransactionScope(db),
        partial(record_observation, db),
        SqliteRunQueryService(db).unfinished_tool_calls,
        SqliteHistoryRecorder(db),
    )


async def tool_events(
    db: SqliteDatabase, run_id: RunId = owner
) -> list[tuple[str, str, str | None]]:
    async with db.connection() as connection:
        rows = await connection.exec_driver_sql(
            """SELECT tool_call_id, kind, detail FROM run_events
               WHERE run_id = ? AND tool_call_id IS NOT NULL ORDER BY id""",
            (run_id.value,),
        )
    return [
        (row["tool_call_id"], row["kind"], row["detail"]) for row in rows.mappings()
    ]


async def test_restart_settles_only_unfinished_calls(
    database: SqliteDatabase, manager: ToolExecutionManager, tmp_path: Path
) -> None:
    started, release = asyncio.Event(), asyncio.Event()

    async def slow_action() -> None:
        started.set()
        await release.wait()

    async def first_action() -> str:
        return "kept output"

    snapshot = tmp_path / "reopened.sqlite3"
    async with asyncio.timeout(5):
        first = await manager.submit("shell", "first", {}, first_action)
        assert await manager.result(first) == "kept output"
        second = await manager.submit("shell", "second", {}, slow_action)
        await started.wait()
        await manager.report_progress(second, {"stdout": "working"})
        third = await manager.submit("shell", "third", {}, slow_action)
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
    ] == [
        ("second", ToolExecutionId(second)),
        ("third", ToolExecutionId(third)),
    ]
    recover = recovery(db)
    await recover.execute()
    await recover.execute()
    run = await SqliteRunRepository(db).get(owner)
    assert run is not None and run.status == "interrupted"
    assert await query.unfinished_tool_calls(owner) == []
    repository = SqliteToolExecutionRepository(db)
    completed = await repository.get(owner, "first")
    assert completed is not None and completed.state == "completed"
    assert completed.result == "kept output"
    for call_id in ("second", "third"):
        execution = await repository.get(owner, call_id)
        assert execution is not None and execution.state == "interrupted"
    assert [
        row
        for row in await tool_events(db)
        if row[1] not in ("tool_call", "tool_started")
    ] == [
        ("first", "tool_result", "kept output"),
        ("second", "tool_interrupted", "Tool execution was interrupted."),
        ("third", "tool_interrupted", "Tool execution was interrupted."),
    ]


async def test_failed_history_write_leaves_the_call_recoverable(
    database: SqliteDatabase,
) -> None:
    calls = 0

    async def broken_projection(event: RunObservation) -> None:
        await record_observation(database, event)
        if (
            isinstance(event.observed, ToolFinished)
            and event.observed.outcome == "completed"
        ):
            raise RuntimeError("write failed")

    async def action() -> str:
        nonlocal calls
        calls += 1
        return "applied"

    executions = manager_for(database, record=broken_projection)
    edit = await executions.submit("apply_patch", "edit", {}, action)
    with pytest.raises(AgentObservationError):
        await executions.result(edit)
    [unsettled] = await SqliteRunQueryService(database).unfinished_tool_calls(owner)
    assert unsettled.call_id == "edit"
    assert unsettled.execution_id == ToolExecutionId(edit)
    execution = await SqliteToolExecutionRepository(database).get(owner, "edit")
    assert execution is not None and execution.state == "running"
    assert execution.result is None
    with pytest.raises(AgentCleanupError):
        await executions.close()
    assert calls == 1
    await recovery(database).execute()
    assert await tool_events(database) == [
        ("edit", "tool_call", "{}"),
        ("edit", "tool_started", None),
        ("edit", "tool_interrupted", "Tool execution was interrupted."),
    ]


async def test_agent_drains_tools_before_workspace_and_releases_reservation(
    tmp_path: Path,
) -> None:
    database = SqliteDatabase(tmp_path / "state.sqlite3")
    await database.initialize()
    session_id = SessionId("session")
    await add_run(database, owner, session_id, running=False)
    entered, cleaning, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    closing, close_release = asyncio.Event(), asyncio.Event()

    async def slow() -> str:
        """Wait for cancellation."""
        try:
            entered.set()
            await asyncio.Event().wait()
            return "done"
        finally:
            cleaning.set()
            await release.wait()

    @asynccontextmanager
    async def open_workspace(_: RunId, _session: Session) -> AsyncGenerator[None]:
        try:
            yield
        finally:
            assert release.is_set()
            closing.set()
            await close_release.wait()

    sessions = SqliteSessionRepository(database)
    runs = SqliteRunRepository(database)
    transaction = SqliteTransactionScope(database)
    runtime = Agent(AgentConfig("openai:test"))
    runtime._runner._model = AgentTestModel(
        call_tools=["slow"], custom_output_text="Done"
    )
    agent = XiCodingAgent(
        {ModelProfile.MEDIUM: runtime},
        lambda _: (slow,),
        ListPendingInstructions(SqliteRunQueryService(database).pending_instructions),
        AcknowledgeInstructionDelivery(
            runs, transaction, sessions, SqliteHistoryRecorder(database)
        ),
        runs,
        transaction,
        partial(record_observation, database),
    )
    execute = ExecuteRun(
        sessions,
        runs,
        SqliteTransactionRunner(transaction),
        agent,
        open_workspace,
        lambda _session, _run: nullcontext(),
        InMemorySessionJobQueue(
            SessionJobService(InMemorySessionJobRepository()), database.after_commit
        ),
        AgentContextService(
            database,
            SqliteRunHistory(database, FileToolOutputStore(tmp_path / "outputs")),
            {ModelProfile.MEDIUM: ContextBudget(32768)},
        ),
        SqliteHistoryRecorder(database),
    )
    async with asyncio.timeout(5):
        task = asyncio.create_task(execute.execute(session_id, owner))
        try:
            await entered.wait()
            task.cancel()
            await cleaning.wait()
            session = await sessions.get(session_id)
            assert session and session.active_run_id == owner and not task.done()
            assert not closing.is_set()
            release.set()
            await closing.wait()
            session = await sessions.get(session_id)
            assert session and session.active_run_id == owner and not task.done()
        finally:
            release.set()
            close_release.set()
            result = await task
        assert result == "interrupted"
    session = await sessions.get(session_id)
    assert session and session.active_run_id is None
    assert [kind for _, kind, _ in await tool_events(database)] == [
        "tool_call",
        "tool_started",
        "tool_cancelled",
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

    async def action() -> str:
        if failed:
            raise ValueError("action failed")
        return "action completed"

    executions = manager_for(database, record=pause_outcome)
    async with asyncio.timeout(5):
        await executions.submit("apply_patch", "edit", {}, action)
        await writing.wait()
        stopper = asyncio.create_task(executions.close())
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

    async def action() -> None:
        invoked.set()

    executions = manager_for(database, transaction=transaction)
    async with asyncio.timeout(5):
        registration = asyncio.create_task(
            executions.submit("apply_patch", "edit", {}, action)
        )
        await transaction.committed.wait()
        registration.cancel()
        transaction.resume.set()
        with pytest.raises(asyncio.CancelledError):
            await registration
        await executions.close()
        assert not invoked.is_set()
        assert await SqliteRunQueryService(database).unfinished_tool_calls(owner) == []
        assert await tool_events(database) == [
            ("edit", "tool_call", "{}"),
            ("edit", "tool_cancelled", "Tool execution was cancelled."),
        ]


async def test_history_formatting_failure_preserves_a_successful_action(
    database: SqliteDatabase, manager: ToolExecutionManager
) -> None:
    class Unrepresentable:
        def __str__(self) -> str:
            raise ValueError("unrepresentable value")

    result = Unrepresentable()
    calls = 0

    async def apply() -> object:
        nonlocal calls
        calls += 1
        return result

    edit = await manager.submit("apply_patch", "edit", {}, apply)
    assert await manager.result(edit) is result
    assert calls == 1 and manager.get(edit).state == "completed"
    assert (await tool_events(database))[-1] == (
        "edit",
        "tool_result",
        "Tool completed. Result details were unavailable.",
    )


async def test_progress_commit_cannot_overwrite_a_concurrent_completion(
    database: SqliteDatabase,
) -> None:
    started, finish = asyncio.Event(), asyncio.Event()
    transaction = PauseNextCommit(database)

    async def action() -> str:
        started.set()
        await finish.wait()
        return "done"

    executions = manager_for(database, transaction=transaction)
    try:
        async with asyncio.timeout(5):
            tool = await executions.submit("shell", "slow", {}, action)
            await started.wait()
            transaction.pause = True
            progress = asyncio.create_task(
                executions.report_progress(tool, {"stdout": "working"})
            )
            await transaction.committed.wait()
            result = asyncio.create_task(executions.result(tool))
            finish.set()
            try:
                await asyncio.wait({result}, timeout=0.2)
            finally:
                transaction.resume.set()
            await progress
            assert await result == "done"
            completed = executions.get(tool)
            assert completed.state == "completed" and completed.progress is None
            with pytest.raises(ToolError):
                await executions.report_progress(tool, {"stdout": "late"})
            assert (await tool_events(database))[-1] == (
                "slow",
                "tool_result",
                "done",
            )
    finally:
        transaction.resume.set()
        await executions.close()


@pytest.mark.parametrize("stop_before_admission", [True, False])
async def test_stop_request_racing_tool_admission_is_normal_cancellation(
    database: SqliteDatabase, stop_before_admission: bool
) -> None:
    transaction = PauseNextCommit(database)
    executions = manager_for(database, transaction=transaction)
    calls = 0

    async def stop() -> None:
        runs = SqliteRunRepository(database)
        async with database.transaction_scope():
            run = await runs.get(owner)
            assert run is not None
            await runs.save(run.request_stop())

    async def action() -> None:
        nonlocal calls
        calls += 1

    async with asyncio.timeout(5):
        try:
            if stop_before_admission:
                await stop()
                with pytest.raises(asyncio.CancelledError):
                    await executions.submit("shell", "call", {}, action)
                assert await tool_events(database) == []
            else:
                transaction.pause = True
                task = asyncio.create_task(
                    executions.submit("shell", "call", {}, action)
                )
                await transaction.committed.wait()
                try:
                    await stop()
                finally:
                    transaction.resume.set()
                execution_id = await task
                with pytest.raises(asyncio.CancelledError):
                    await executions.result(execution_id)
                assert [kind for _, kind, _ in await tool_events(database)] == [
                    "tool_call",
                    "tool_cancelled",
                ]
        finally:
            transaction.resume.set()
            await executions.close()
    assert calls == 0
    assert await SqliteRunQueryService(database).unfinished_tool_calls(owner) == []

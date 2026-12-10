import asyncio
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest
from agent import AgentObserver, AgentRequest
from agent import ModelUsage as RuntimeUsage
from agent_context import ContextBudget, Summary
from pydantic import TypeAdapter
from xi.application.environment import SaveEnvironmentRequest
from xi.application.run import (
    EXECUTION_PURPOSE,
    RUN_SUMMARY_PURPOSE,
    SESSION_SUMMARY_PURPOSE,
    AgentMetrics,
    AgentText,
    CodingAgentRequest,
    InferenceUsageRecord,
    ModelUsage,
    SendMessageRequest,
    SummarizeRun,
)
from xi.application.session import CreateSessionRequest, RenameSessionRequest
from xi.composition import AppContainer, Settings
from xi.domain.run import RunId, RunSummary
from xi.domain.session import SessionId
from xi.domain.session_job import RunExecution, RunSummarization, SessionSummarization
from xi.infrastructure.agent_context import AgentContextService, RunHistorySummarizer

from .support import RecordingAgent, make_container, make_summary_agent


async def _session(container: AppContainer) -> SessionId:
    environment = await container.save_environment.execute(
        SaveEnvironmentRequest(name="Test", repositories=["example/repo"])
    )
    session = await container.create_session.execute(
        CreateSessionRequest(environment_id=environment.environment.id)
    )
    return SessionId(session.session.id)


async def _queue(container: AppContainer, session: SessionId, prompt: str) -> RunId:
    result = await container.send_message.execute(
        session.value, SendMessageRequest(prompt=prompt)
    )
    return RunId(result.run.id)


async def _complete(container: AppContainer, run_id: RunId) -> None:
    async with container.transaction_scope():
        run = await container.run_repository.get(run_id)
        assert run is not None
        await container.run_repository.save(run.start().finish("completed", "Done"))
        await container.history_recorder.record(run_id, "completed", "Done")


async def test_recovery_schedules_unsummarized_runs_before_queued_work(
    tmp_path: Path,
) -> None:
    settings = Settings(tmp_path)
    original = make_container(settings, agent=RecordingAgent())
    await original.database.initialize()
    session = await _session(original)
    first = await _queue(original, session, "First task")
    await _complete(original, first)
    second = await _queue(original, session, "Second task")
    await _complete(original, second)
    cancelled = await _queue(original, session, "Withdrawn")
    await original.cancel_queued_run.execute(session.value, cancelled.value)
    third = await _queue(original, session, "Next task")

    restarted = make_container(settings, agent=RecordingAgent())
    await restarted.database.initialize()
    await restarted.recover_session_jobs.execute()
    await restarted.recover_session_jobs.execute()
    assert [job.operation for job in restarted.session_jobs.list(session)] == [
        RunSummarization(first),
        RunSummarization(second),
        RunExecution(third),
    ]


async def test_summary_uses_original_records_and_is_persisted_once(
    tmp_path: Path,
) -> None:
    prompts: list[str] = []

    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[Summary],
        stream_events: bool,
    ) -> Summary:
        prompts.append(request.prompt)
        assert "references" in request.instructions
        return Summary("Repair parser", "Parser repaired; verification pending.")

    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        summary_agent=make_summary_agent(generate),
    )
    await container.database.initialize()
    session = await _session(container)
    run_id = await _queue(container, session, "Repair parser")
    await container.run_observations.record(run_id, AgentText("Changed parser.py"))
    await _complete(container, run_id)
    before = await container.run_history_query_service.read(session, run_id, None, 20)

    await container.summarize_run.execute(session, run_id)
    await container.summarize_run.execute(session, run_id)
    assert len(prompts) == 1
    assert "Repair parser" in prompts[0] and "Changed parser.py" in prompts[0]
    assert "Final status: completed" in prompts[0]
    source = json.loads(prompts[0])
    assert source["previous_summary"] is None

    restarted = make_container(Settings(tmp_path), agent=RecordingAgent())
    await restarted.database.initialize()
    run = await restarted.run_repository.get(run_id)
    assert run is not None
    assert run.summary == RunSummary(
        "Repair parser", "Parser repaired; verification pending."
    )
    assert run.status == "completed"
    detail = await restarted.get_session_run.execute(session.value, run_id.value)
    assert detail.summary is not None
    assert detail.summary.title == "Repair parser"
    assert detail.summary.content == "Parser repaired; verification pending."
    listed = await restarted.list_session_runs.execute(session.value)
    assert all(item.summary is None for item in listed.runs)
    after = await restarted.run_history_query_service.read(session, run_id, None, 20)
    assert after == before
    await restarted.recover_session_jobs.execute()
    assert [job.operation for job in restarted.session_jobs.list()] == [
        SessionSummarization(run_id)
    ]


async def test_summary_notifications_follow_committed_state(tmp_path: Path) -> None:
    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    await container.database.initialize()
    session = await _session(container)
    run_id = await _queue(container, session, "Inspect")
    await _complete(container, run_id)
    with container.event_feed.subscribe(session, False) as updates:
        with pytest.raises(RuntimeError, match="rollback"):
            async with container.transaction_scope():
                run = await container.run_repository.get(run_id)
                assert run is not None
                await container.run_repository.save(
                    run.with_summary(RunSummary("Discarded", "Discarded body"))
                )
                await container.session_summaries.update_title(session, "Discarded")
                assert not updates.summary_updates
                raise RuntimeError("rollback")
        assert not updates.summary_updates
        async with container.transaction_scope():
            run = await container.run_repository.get(run_id)
            assert run is not None and run.summary is None
            await container.run_repository.save(
                run.with_summary(RunSummary("Run", "Run body"))
            )
            await container.session_summaries.update_title(session, "Session")
            assert not updates.summary_updates
        assert updates.summary_updates == {run_id, None}
        updates.summary_updates.clear()
        async with container.transaction_scope():
            await container.session_summaries.advance(
                session, run_id, "Session body", after=None
            )
            assert not updates.summary_updates
        assert updates.summary_updates == {None}
        detail = await container.get_session_summary.execute(session.value)
        assert detail is not None and detail.content == "Session body"


async def test_failed_summary_leaves_run_outcome_and_uses_raw_history(
    tmp_path: Path,
) -> None:
    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[Summary],
        stream_events: bool,
    ) -> Summary:
        raise RuntimeError("Provider unavailable")

    agent = RecordingAgent()
    container = make_container(
        Settings(tmp_path),
        agent=agent,
        summary_agent=make_summary_agent(generate),
    )
    await container.database.initialize()
    session = await _session(container)
    first = await _queue(container, session, "Keep this constraint")
    second = await _queue(container, session, "Continue")
    worker = asyncio.create_task(container.session_job_worker.run())
    try:
        second_job = next(
            job
            for job in container.session_jobs.list(session)
            if job.operation == RunExecution(second)
        )
        result = await container.session_jobs.wait(second_job.id, timeout=8)
        assert result.status == "completed"
        saved = await container.run_repository.get(first)
        assert saved is not None and saved.status == "completed"
        assert saved.summary is None
        assert len(agent.runs) == 2
        assert "Keep this constraint" in agent.runs[1].context
        assert "summary unavailable" in agent.runs[1].context
        assert any(
            job.operation == RunSummarization(first) and job.status == "failed"
            for job in container.session_jobs.list(session)
        )
    finally:
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker


async def test_context_prioritizes_recent_detail(
    tmp_path: Path,
) -> None:
    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    await container.database.initialize()
    session = await _session(container)
    old = await _queue(container, session, "Old work")
    recent = await _queue(container, session, "Recent work")
    for run_id, title, content in (
        (old, "Old title", "x" * 2000),
        (recent, "Recent title", "Detailed recent outcome"),
    ):
        await _complete(container, run_id)
        async with container.transaction_scope():
            run = await container.run_repository.get(run_id)
            assert run is not None
            await container.run_repository.save(
                run.with_summary(RunSummary(title, content))
            )
    current_id = await _queue(container, session, "Continue")
    current = await container.run_repository.get(current_id)
    assert current is not None
    budget = ContextBudget(350, estimator=lambda text: len(text.encode("utf-8")))
    contexts = AgentContextService(
        container.database,
        container.run_history,
        budget,
    )
    context = await contexts.build(
        current.session_id, current.id, instruction=current.initial_instruction.prompt
    )
    entries = json.loads(context)["entries"]
    assert [(entry["reference"], entry["level"]) for entry in entries] == [
        (old.value, 1),
        (recent.value, 0),
    ]
    assert "Old title" in context
    assert "Detailed recent outcome" in context
    assert "x" * 2000 not in context
    assert budget.allows(context + current.initial_instruction.prompt)


async def test_large_unsummarized_run_falls_back_without_context_overflow(
    tmp_path: Path,
) -> None:
    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    await container.database.initialize()
    session = await _session(container)
    old = await _queue(container, session, "Keep this constraint")
    original = "x" * 30000 + " tail of original"
    await container.run_observations.record(old, AgentText(original))
    await _complete(container, old)
    current_id = await _queue(container, session, "Continue")
    current = await container.run_repository.get(current_id)
    assert current is not None
    budget = ContextBudget(350, estimator=lambda text: len(text.encode("utf-8")))
    context = await AgentContextService(
        container.database,
        container.run_history,
        budget,
    ).build(
        current.session_id, current.id, instruction=current.initial_instruction.prompt
    )
    assert [entry["reference"] for entry in json.loads(context)["entries"]] == [
        old.value
    ]
    assert "summary unavailable" in context
    assert "Keep this constraint" in context
    assert budget.allows(context + current.initial_instruction.prompt)
    recorded = [
        entry.text
        async for entry in container.run_history.records(session, old)
        if entry.kind == "text" and entry.field == "text"
    ]
    assert "".join(recorded) == original


async def test_summary_usage_survives_retries_batches_and_reload(
    tmp_path: Path,
) -> None:
    calls = 0
    measured = RuntimeUsage(1, 100, 20, 0, 0, 0, Decimal("0.02"))

    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[Summary],
        stream_events: bool,
    ) -> Summary:
        nonlocal calls
        calls += 1
        await observer.on_event(replace(measured, cost_usd=None))
        await observer.on_event(measured)
        await observer.on_event(measured)
        if calls == 1:
            raise RuntimeError("Failed after a billed request")
        return Summary("Work", "Recorded work.")

    settings = Settings(tmp_path)
    container = make_container(
        settings,
        agent=RecordingAgent(),
        summary_agent=make_summary_agent(generate),
    )
    await container.database.initialize()
    session = await _session(container)
    run_id = await _queue(container, session, "Do the work")
    execution = ModelUsage(1, 40, 10, 0, 0, 0, Decimal("0.01"))
    await container.run_observations.record(
        run_id, InferenceUsageRecord(run_id.value, EXECUTION_PURPOSE, execution)
    )
    for n in range(8):
        await container.run_observations.record(
            run_id, AgentText(f"Record {n}: " + "x" * 600)
        )
    await _complete(container, run_id)
    async with container.database.connection() as connection:
        rows = await connection.exec_driver_sql("SELECT max(id) FROM run_events")
        cursor = int(rows.scalar())

    summarizer = RunHistorySummarizer(
        make_summary_agent(generate),
        ContextBudget(3200, estimator=lambda text: len(text.encode("utf-8"))),
        container.run_history,
        container.run_observations,
    )
    summarize = SummarizeRun(
        container.run_repository, summarizer, container.transaction_scope
    )
    await summarize.execute(session, run_id)
    assert calls > 2
    await summarize.execute(session, run_id)
    delta = await container.list_session_runs.execute(session.value, after=cursor)
    assert len(delta.runs) == 1 and delta.partial
    run = delta.runs[0]
    assert run.usage is not None
    summary = run.usage.by_purpose[RUN_SUMMARY_PURPOSE]
    assert summary.requests == calls
    assert summary.cost_usd == Decimal("0.02") * calls
    assert not summary.cost_incomplete
    assert run.usage.total.requests == calls + 1
    assert run.usage.total.cost_usd == Decimal("0.01") + Decimal("0.02") * calls
    assert delta.session_usage and delta.session_usage.recorded == run.usage

    restarted = make_container(settings, agent=RecordingAgent())
    await restarted.database.initialize()
    restored = await restarted.get_session_run.execute(session.value, run_id.value)
    assert restored.usage == run.usage


async def test_failed_summary_retains_measured_and_unknown_attempts(
    tmp_path: Path,
) -> None:
    calls = 0

    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[Summary],
        stream_events: bool,
    ) -> Summary:
        nonlocal calls
        calls += 1
        usage = RuntimeUsage(1, 12, 3, 0, 0, 0, Decimal("0.01"))
        await observer.on_event(usage if calls == 1 else replace(usage, cost_usd=None))
        raise RuntimeError("Provider unavailable")

    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        summary_agent=make_summary_agent(generate),
    )
    await container.database.initialize()
    session = await _session(container)
    run_id = await _queue(container, session, "Do the work")
    await _complete(container, run_id)
    with pytest.raises(RuntimeError, match="Provider unavailable"):
        await container.summarize_run.execute(session, run_id)
    run = await container.get_session_run.execute(session.value, run_id.value)
    assert run.status == "completed"
    assert run.usage is not None
    summary = run.usage.by_purpose[RUN_SUMMARY_PURPOSE]
    assert summary.requests == 2
    assert summary.input_tokens == 24
    assert summary.cost_usd == Decimal("0.01")
    assert summary.cost_incomplete
    assert run.usage.total.cost_usd == Decimal("0.01")
    assert run.usage.total.cost_incomplete
    assert run.usage.total.usage_incomplete
    saved = await container.run_repository.get(run_id)
    assert saved is not None and saved.summary is None


async def test_legacy_usage_migration_preserves_known_cost(tmp_path: Path) -> None:
    settings = Settings(tmp_path)
    container = make_container(settings, agent=RecordingAgent())
    await container.database.initialize()
    session = await _session(container)
    run_id = await _queue(container, session, "Old work")
    await _complete(container, run_id)
    execution = ModelUsage(1, 40, 10, 0, 0, 0, Decimal("0.01"))
    async with container.transaction_scope():
        run = await container.run_repository.get(run_id)
        assert run is not None
        await container.run_repository.save(
            run.with_summary(RunSummary("Old work", "Recorded before metering."))
        )
        async with container.database.write_connection() as connection:
            await connection.exec_driver_sql("DROP TABLE alembic_version")
            await connection.exec_driver_sql("DROP TABLE inference_usage")
            await connection.exec_driver_sql("DROP TABLE run_metrics")
            await connection.exec_driver_sql(
                "CREATE TABLE run_usage (run_id TEXT PRIMARY KEY, summary TEXT NOT NULL)"
            )
            await connection.exec_driver_sql(
                "INSERT INTO run_usage VALUES (?, ?)",
                (
                    run_id.value,
                    json.dumps(
                        {
                            **TypeAdapter(ModelUsage).dump_python(
                                execution, mode="json"
                            ),
                            "tool_calls": 2,
                            "peak_context_window_used": 0.25,
                            "history_tokens_estimate": 400,
                        }
                    ),
                ),
            )

    restarted = make_container(settings, agent=RecordingAgent())
    await restarted.database.initialize()
    await restarted.database.initialize()
    restored = await restarted.get_session_run.execute(session.value, run_id.value)
    assert restored.usage is not None
    assert restored.usage.total.cost_usd == Decimal("0.01")
    assert (
        restored.usage.total.cost_incomplete and restored.usage.total.usage_incomplete
    )
    assert restored.usage.total.input_tokens == 40
    assert restored.usage.by_purpose[EXECUTION_PURPOSE] == execution
    assert restored.metrics == AgentMetrics(2, 0.25, 400)
    legacy = restored.usage.by_purpose[RUN_SUMMARY_PURPOSE]
    assert legacy.cost_usd is None and legacy.usage_incomplete
    assert set(restored.usage.by_purpose) == {EXECUTION_PURPOSE, RUN_SUMMARY_PURPOSE}


async def test_session_summary_catches_up_and_resumes_from_last_run(
    tmp_path: Path,
) -> None:
    requests: list[dict[str, object]] = []

    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[Summary],
        stream_events: bool,
    ) -> Summary:
        requests.append(json.loads(request.prompt))
        await observer.on_event(RuntimeUsage(1, 100, 20, 0, 0, 0, Decimal("0.02")))
        return Summary("Parser migration", "Current state.")

    settings = Settings(tmp_path)
    original = make_container(
        settings,
        agent=RecordingAgent(),
        session_summary_agent=make_summary_agent(generate),
    )
    await original.database.initialize()
    session = await _session(original)
    late = await _queue(original, session, "Late older summary")
    older = await _queue(original, session, "Older raw prompt")
    newest = await _queue(original, session, "Newest raw prompt")
    subsequent = await _queue(original, session, "Subsequent summary")
    for run_id in (late, older, newest, subsequent):
        await _complete(original, run_id)

    # Summaries become available out of execution order.
    async def store_summary(run_id: RunId) -> None:
        async with original.transaction_scope():
            run = await original.run_repository.get(run_id)
            assert run is not None
            await original.run_repository.save(
                run.with_summary(RunSummary("Run title", "Recorded work."))
            )

    await store_summary(newest)
    await store_summary(older)
    await original.summarize_session.execute(session, newest)
    initial = await original.get_session.execute(session.value)
    assert initial.session.title is None
    assert initial.session.summary_title is None
    assert initial.summary is not None
    assert initial.summary.content == "Current state."
    assert await original.get_session_summary.execute(session.value) == initial.summary
    assert requests[0]["previous_summary"] is None
    run_context = cast(dict[str, object], requests[0]["run_context"])
    entries = cast(list[dict[str, object]], run_context["entries"])
    assert [entry["reference"] for entry in entries] == [
        older.value,
        newest.value,
    ]

    renamed = await original.rename_session.execute(
        session.value, RenameSessionRequest(title="My workspace")
    )
    assert renamed.summary_title is None
    await store_summary(late)
    assert await original.session_summaries.pending_run(session) is None
    await store_summary(subsequent)

    restarted = make_container(
        settings,
        agent=RecordingAgent(),
        session_summary_agent=make_summary_agent(generate),
    )
    await restarted.database.initialize()
    await restarted.recover_session_jobs.execute()
    (job,) = restarted.session_jobs.list(session)
    assert job.operation == SessionSummarization(subsequent)
    worker = asyncio.create_task(restarted.session_job_worker.run())
    try:
        result = await restarted.session_jobs.wait(job.id, timeout=5)
        assert result.status == "completed"
    finally:
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker

    checkpoint = await restarted.session_summaries.checkpoint(session)
    assert checkpoint is not None and checkpoint.run_id == subsequent
    assert len(requests) == 2
    assert requests[1]["previous_summary"] == {
        "title": None,
        "content": initial.summary.content,
    }
    run_context = cast(dict[str, object], requests[1]["run_context"])
    entries = cast(list[dict[str, object]], run_context["entries"])
    assert [entry["reference"] for entry in entries] == [subsequent.value]
    (item,) = (await restarted.list_sessions.execute()).sessions
    assert item.title == "My workspace"
    assert item.summary_title is None
    run = await restarted.get_session_run.execute(session.value, subsequent.value)
    assert run.usage is not None
    assert run.usage.by_purpose[SESSION_SUMMARY_PURPOSE].cost_usd == Decimal("0.02")
    await restarted.recover_session_jobs.execute()
    assert restarted.session_jobs.list(session) == (result,)


async def test_run_worker_updates_titles_at_start_and_content_after_completion(
    tmp_path: Path,
) -> None:
    started, release = asyncio.Event(), asyncio.Event()
    title_requests: list[dict[str, object]] = []

    class BlockingAgent(RecordingAgent):
        async def run(self, request: CodingAgentRequest) -> str:
            started.set()
            await release.wait()
            return await super().run(request)

    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[Summary],
        stream_events: bool,
    ) -> Summary:
        source = json.loads(request.prompt)
        if "user_instruction" in source:
            title_requests.append(source)
            return Summary(source["user_instruction"], "Unused")
        return Summary("Do not apply this title", "Updated session content.")

    container = make_container(
        Settings(tmp_path),
        agent=BlockingAgent(),
        session_summary_agent=make_summary_agent(generate),
    )
    await container.database.initialize()
    session = await _session(container)
    first = await _queue(container, session, "Repair the parser")
    worker = asyncio.create_task(container.session_job_worker.run())

    async def wait_title(title: str) -> None:
        async with asyncio.timeout(5):
            while True:
                detail = await container.get_session.execute(session.value)
                if detail.session.summary_title == title:
                    return
                await asyncio.sleep(0.01)

    async def wait_summary(run_id: RunId) -> None:
        async with asyncio.timeout(5):
            while True:
                checkpoint = await container.session_summaries.checkpoint(session)
                if checkpoint is not None and checkpoint.run_id == run_id:
                    return
                await asyncio.sleep(0.01)

    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        await wait_title("Repair the parser")
        initial = await container.get_session.execute(session.value)
        assert initial.session.title is None
        assert initial.summary is not None and initial.summary.content == ""
        assert initial.runs[0].status == "running"
        release.set()
        await wait_summary(first)
        after_first = await container.get_session.execute(session.value)
        assert after_first.session.summary_title == "Repair the parser"
        assert after_first.summary is not None
        assert after_first.summary.content == "Updated session content."

        await container.rename_session.execute(
            session.value, RenameSessionRequest(title="My workspace")
        )
        started.clear()
        release.clear()
        second = await _queue(container, session, "Review database access")
        await asyncio.wait_for(started.wait(), timeout=5)
        await wait_title("Review database access")
        during_second = await container.get_session.execute(session.value)
        assert during_second.session.title == "My workspace"
        assert during_second.summary is not None
        assert during_second.summary.content == "Updated session content."
        assert title_requests[1]["previous_summary"] == {
            "title": "Repair the parser",
            "content": "Updated session content.",
        }
        run_context = cast(dict[str, object], title_requests[1]["run_context"])
        entries = cast(list[dict[str, object]], run_context["entries"])
        assert [entry["reference"] for entry in entries] == [first.value]
        release.set()
        await wait_summary(second)
        final = await container.get_session.execute(session.value)
        assert final.session.title == "My workspace"
        assert final.session.summary_title == "Review database access"
    finally:
        release.set()
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker

import asyncio
import json
import sqlite3
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest
from agent import AgentObserver, AgentRequest
from agent import ModelUsage as RuntimeUsage
from agent_context import ContextBudget
from pydantic import BaseModel, TypeAdapter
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
from xi.domain.session_job import RunExecution, SessionSummarization
from xi.infrastructure.agent_context import AgentContextService, RunHistorySummarizer
from xi_config import ModelProfile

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


async def test_recovery_prepares_only_sessions_with_queued_work(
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
    dormant = await _session(original)
    dormant_run = await _queue(original, dormant, "Old work")
    await _complete(original, dormant_run)

    restarted = make_container(settings, agent=RecordingAgent())
    await restarted.database.initialize()
    await restarted.recover_session_jobs.execute()
    await restarted.recover_session_jobs.execute()
    assert [job.operation for job in restarted.session_jobs.list(session)] == [
        SessionSummarization(second, requires_queued_run=True),
        RunExecution(third),
    ]
    assert not restarted.session_jobs.list(dormant)


async def test_cancel_queued_run_cancels_preparation_before_inference(
    tmp_path: Path,
) -> None:
    settings = Settings(tmp_path)
    original = make_container(settings, agent=RecordingAgent())
    await original.database.initialize()
    session = await _session(original)
    previous = await _queue(original, session, "Old work")
    await _complete(original, previous)

    restarted = make_container(settings, agent=RecordingAgent())
    await restarted.database.initialize()
    await restarted.recover_session_jobs.execute()
    current = await _queue(restarted, session, "Continue")
    summary, execution = restarted.session_jobs.list(session)
    assert summary.operation == SessionSummarization(
        previous, requires_queued_run=True
    )
    assert execution.operation == RunExecution(current)

    await restarted.cancel_queued_run.execute(session.value, current.value)
    assert restarted.session_jobs.get(summary.id).status == "cancelled"
    assert restarted.session_jobs.get(execution.id).status == "cancelled"
    assert restarted.session_jobs.claim_ready() == ()
    saved = await restarted.run_repository.get(previous)
    assert saved is not None and saved.summary is None


async def test_summary_uses_original_records_and_is_persisted_once(
    tmp_path: Path,
) -> None:
    prompts: list[str] = []

    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
        prompts.append(request.prompt)
        assert "references" in request.instructions
        assert "60 characters" in request.instructions
        assert "1000 characters" in request.instructions
        return {
            "title": "Repair parser",
            "content": "Parser repaired; verification pending.",
        }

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
    listed = await restarted.get_run_list.execute(session.value)
    assert all(item.summary is None for item in listed.runs)
    after = await restarted.run_history_query_service.read(session, run_id, None, 20)
    assert after == before
    await restarted.recover_session_jobs.execute()
    assert not restarted.session_jobs.list()


async def test_failed_summary_leaves_run_outcome_and_uses_raw_history(
    tmp_path: Path,
) -> None:
    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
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
            job.operation == SessionSummarization(first) and job.status == "failed"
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
    queued = await container.send_message.execute(
        session.value,
        SendMessageRequest(prompt="Continue", model_profile=ModelProfile.HIGH),
    )
    current = await container.run_repository.get(RunId(queued.run.id))
    assert current is not None
    budget = ContextBudget(350, estimator=lambda text: len(text.encode("utf-8")))
    larger_budget = ContextBudget(4000, estimator=budget.estimator)
    contexts = AgentContextService(
        container.database,
        container.run_history,
        {ModelProfile.MEDIUM: budget, ModelProfile.HIGH: larger_budget},
    )
    context = await contexts.build(
        current.session_id,
        current.id,
        instruction=current.initial_instruction.prompt,
        model_profile=ModelProfile.MEDIUM,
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

    larger_context = await contexts.build(
        current.session_id,
        current.id,
        instruction=current.initial_instruction.prompt,
        model_profile=current.model_profile,
    )
    assert "x" * 2000 in larger_context
    assert "Detailed recent outcome" in larger_context
    assert larger_budget.allows(larger_context + current.initial_instruction.prompt)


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
        {ModelProfile.MEDIUM: budget},
    ).build(
        current.session_id,
        current.id,
        instruction=current.initial_instruction.prompt,
        model_profile=current.model_profile,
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
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
        nonlocal calls
        calls += 1
        await observer.on_event(replace(measured, cost_usd=None))
        await observer.on_event(measured)
        await observer.on_event(measured)
        if calls == 1:
            raise RuntimeError("Failed after a billed request")
        return {"title": "Work", "content": "Recorded work."}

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
    snapshot = await container.get_run_page.execute(session.value)
    assert len(snapshot.runs) == 1
    run = snapshot.runs[0]
    assert run.usage is not None
    summary = run.usage.by_purpose[RUN_SUMMARY_PURPOSE]
    assert summary.requests == calls
    assert summary.cost_usd == Decimal("0.02") * calls
    assert not summary.cost_incomplete
    assert run.usage.total.requests == calls + 1
    assert run.usage.total.cost_usd == Decimal("0.01") + Decimal("0.02") * calls
    assert snapshot.session_usage and snapshot.session_usage.recorded == run.usage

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
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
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


async def test_legacy_usage_migration_preserves_known_cost(
    tmp_path: Path, legacy_database: Path
) -> None:
    settings = Settings(tmp_path)
    session, run_id = SessionId("session"), RunId("run")
    execution = ModelUsage(1, 40, 10, 0, 0, 0, Decimal("0.01"))
    with sqlite3.connect(legacy_database) as connection:
        connection.executescript("""
            INSERT INTO instructions VALUES ('initial','session','Old work','2026-01-01T00:00:00Z');
            INSERT INTO runs(id,session_id,initial_instruction_id,status,created_at,outcome_text,summary_title,summary)
                VALUES ('run','session','initial','completed','2026-01-01T00:00:00Z','Done','Old work','Recorded before metering.');
            DROP TABLE inference_usage;
            DROP TABLE run_metrics;
            CREATE TABLE run_usage (run_id TEXT PRIMARY KEY, summary TEXT NOT NULL);
        """)
        connection.execute(
            "INSERT INTO run_usage VALUES (?, ?)",
            (
                run_id.value,
                json.dumps(
                    {
                        **TypeAdapter(ModelUsage).dump_python(execution, mode="json"),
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


@pytest.mark.parametrize("with_checkpoint", [False, True])
async def test_session_summary_catches_up_at_most_three_runs(
    tmp_path: Path, with_checkpoint: bool
) -> None:
    requests: list[dict[str, object]] = []
    generated: list[str] = []

    async def generate_run(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
        generated.append(request.prompt)
        return {"title": "Run title", "content": "Generated work."}

    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
        requests.append(json.loads(request.prompt))
        await observer.on_event(RuntimeUsage(1, 100, 20, 0, 0, 0, Decimal("0.02")))
        return {"content": f"State {len(requests)}."}

    settings = Settings(tmp_path)
    original = make_container(
        settings,
        agent=RecordingAgent(),
        summary_agent=make_summary_agent(generate_run),
        session_summary_agent=make_summary_agent(generate),
    )
    await original.database.initialize()
    session = await _session(original)
    run_ids = [await _queue(original, session, f"Task {n}") for n in range(6)]
    for run_id in run_ids:
        await _complete(original, run_id)

    async def store_summary(run_id: RunId) -> None:
        async with original.transaction_scope():
            run = await original.run_repository.get(run_id)
            assert run is not None
            await original.run_repository.save(
                run.with_summary(RunSummary("Run title", "Recorded work."))
            )

    # A skipped summary must not leak into the new Session summary.
    await store_summary(run_ids[1])
    await store_summary(run_ids[4])
    if with_checkpoint:
        await store_summary(run_ids[0])
        async with original.transaction_scope():
            await original.session_summaries.advance(
                session, run_ids[0], "Prior state.", after=None
            )

    restarted = make_container(
        settings,
        agent=RecordingAgent(),
        summary_agent=make_summary_agent(generate_run),
        session_summary_agent=make_summary_agent(generate),
    )
    await restarted.database.initialize()
    await restarted.recover_session_jobs.execute()
    assert not restarted.session_jobs.list()
    assert not requests and not generated

    next_run = await _queue(restarted, session, "Continue")
    assert [job.operation for job in restarted.session_jobs.list(session)] == [
        SessionSummarization(run_ids[-1], requires_queued_run=True),
        RunExecution(next_run),
    ]
    await restarted.summarize_session.execute(session, run_ids[-1])
    assert len(requests) == 3
    assert len(generated) == 2
    assert requests[0]["previous_summary"] == (
        {"title": None, "content": "Prior state."} if with_checkpoint else None
    )
    for index, request in enumerate(requests):
        context = cast(dict[str, object], request["run_context"])
        entries = cast(list[dict[str, object]], context["entries"])
        assert [entry["reference"] for entry in entries] == [run_ids[index + 3].value]
        if index:
            assert request["previous_summary"] == {
                "title": None,
                "content": f"State {index}.",
            }
    skipped = await restarted.run_repository.get(run_ids[2])
    assert skipped is not None and skipped.summary is None
    checkpoint = await restarted.session_summaries.checkpoint(session)
    assert checkpoint is not None and checkpoint.run_id == run_ids[-1]
    assert checkpoint.summary.content == "State 3."

    await restarted.summarize_session.execute(session, run_ids[-1])
    assert len(requests) == 3 and len(generated) == 2
    await _complete(restarted, next_run)
    await restarted.summarize_session.execute(session, next_run)
    assert len(requests) == 4 and len(generated) == 3
    assert requests[-1]["previous_summary"] == {
        "title": None,
        "content": "State 3.",
    }
    checkpoint = await restarted.session_summaries.checkpoint(session)
    assert checkpoint is not None and checkpoint.run_id == next_run
    run = await restarted.get_session_run.execute(session.value, next_run.value)
    assert run.usage is not None
    assert run.usage.by_purpose[SESSION_SUMMARY_PURPOSE].cost_usd == Decimal("0.02")


@pytest.mark.parametrize("fail_run_summary", [False, True])
async def test_session_summary_retries_from_last_successful_checkpoint(
    tmp_path: Path, fail_run_summary: bool
) -> None:
    calls: list[str] = []
    run_requests: list[str] = []
    failing_run: RunId | None = None

    async def generate_run(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
        run_requests.append(request.prompt)
        if (
            fail_run_summary
            and failing_run is not None
            and f"Run ID: {failing_run.value}" in request.prompt
        ):
            raise RuntimeError("Provider unavailable")
        return {"title": "Run title", "content": "Recorded work."}

    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
        source = json.loads(request.prompt)
        reference = str(source["run_context"]["entries"][0]["reference"])
        calls.append(reference)
        if (
            not fail_run_summary
            and failing_run is not None
            and reference == failing_run.value
        ):
            raise RuntimeError("Provider unavailable")
        return {"content": "Current state."}

    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        summary_agent=make_summary_agent(generate_run),
        session_summary_agent=make_summary_agent(generate),
    )
    await container.database.initialize()
    session = await _session(container)
    first, second, third = [
        await _queue(container, session, f"Task {n}") for n in range(3)
    ]
    for run_id in (first, second, third):
        await _complete(container, run_id)
    failing_run = second
    with pytest.raises(RuntimeError, match="Provider unavailable"):
        await container.summarize_session.execute(session, third)
    checkpoint = await container.session_summaries.checkpoint(session)
    assert checkpoint is not None and checkpoint.run_id == first
    saved = await container.run_repository.get(second)
    assert saved is not None
    assert (saved.summary is None) == fail_run_summary
    latest = await container.run_repository.get(third)
    assert latest is not None and latest.summary is not None

    failing_run = None
    calls.clear()
    run_requests.clear()
    await container.summarize_session.execute(session, third)
    assert calls == [second.value, third.value]
    assert len(run_requests) == (1 if fail_run_summary else 0)
    checkpoint = await container.session_summaries.checkpoint(session)
    assert checkpoint is not None and checkpoint.run_id == third


async def test_run_worker_updates_titles_at_start_and_content_after_completion(
    tmp_path: Path,
) -> None:
    started, release = asyncio.Event(), asyncio.Event()
    title_requests: list[dict[str, object]] = []

    class BlockingAgent(RecordingAgent):
        async def run(self, request: CodingAgentRequest) -> None:
            started.set()
            await release.wait()
            return await super().run(request)

    async def generate(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
        source = json.loads(request.prompt)
        if "user_instruction" in source:
            title_requests.append(source)
            assert "50 characters" in request.instructions
            assert set(output_type.model_fields) == {"title"}
            return {"title": source["user_instruction"]}
        return {"content": "Updated session content."}

    container = make_container(
        Settings(tmp_path),
        agent=BlockingAgent(),
        session_summary_agent=make_summary_agent(generate),
    )
    await container.database.initialize()
    session = await _session(container)
    first = await _queue(container, session, "Repair the parser")
    subscription = container.event_feed.subscribe(session, False)
    updates = subscription.__enter__()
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
        assert updates.summary_updates == {None}
        updates.summary_updates.clear()
        release.set()
        await wait_summary(first)
        assert updates.summary_updates == {first, None}
        updates.summary_updates.clear()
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
        assert updates.summary_updates == {second, None}
    finally:
        release.set()
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker
        subscription.__exit__(None, None, None)

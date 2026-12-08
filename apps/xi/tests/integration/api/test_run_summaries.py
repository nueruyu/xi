import asyncio
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from agent import AgentConfig
from agent import ModelUsage as RuntimeUsage
from agent_context import ContextBudget, Summary
from pydantic import TypeAdapter
from xi.application.environment import SaveEnvironmentRequest
from xi.application.run import (
    EXECUTION_PURPOSE,
    RUN_SUMMARY_PURPOSE,
    AgentMetrics,
    AgentText,
    InferenceUsageRecord,
    ModelUsage,
    SendMessageRequest,
    SummarizeRun,
)
from xi.application.session import CreateSessionRequest
from xi.composition import AppContainer, Settings
from xi.domain.run import RunId, RunSummary
from xi.domain.session import SessionId
from xi.domain.session_job import RunExecution, RunSummarization
from xi.infrastructure.agent_context import (
    AgentContextService,
    ObserveUsage,
    RunHistorySummarizer,
)

from .support import RecordingAgent, make_container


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

    async def infer(content: str, instructions: str, observe: ObserveUsage) -> Summary:
        prompts.append(content)
        assert "references" in instructions
        return Summary("Repair parser", "Parser repaired; verification pending.")

    container = make_container(
        Settings(tmp_path), agent=RecordingAgent(), summary_inference=infer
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
    after = await restarted.run_history_query_service.read(session, run_id, None, 20)
    assert after == before
    await restarted.recover_session_jobs.execute()
    assert restarted.session_jobs.list() == ()


async def test_failed_summary_leaves_run_outcome_and_uses_raw_history(
    tmp_path: Path,
) -> None:
    async def unavailable(
        content: str, instructions: str, observe: ObserveUsage
    ) -> Summary:
        raise RuntimeError("Provider unavailable")

    agent = RecordingAgent()
    container = make_container(
        Settings(tmp_path), agent=agent, summary_inference=unavailable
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

    async def infer(content: str, instructions: str, observe: ObserveUsage) -> Summary:
        nonlocal calls
        calls += 1
        await observe(replace(measured, cost_usd=None))
        await observe(measured)
        await observe(measured)
        if calls == 1:
            raise RuntimeError("Failed after a billed request")
        return Summary("Work", "Recorded work.")

    settings = Settings(tmp_path)
    container = make_container(
        settings, agent=RecordingAgent(), summary_inference=infer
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
        rows = await connection.execute_fetchall("SELECT max(id) FROM run_events")
        cursor = int(next(iter(rows))[0])

    summarizer = RunHistorySummarizer(
        AgentConfig("openai:test"),
        ContextBudget(3200, estimator=lambda text: len(text.encode("utf-8"))),
        container.run_history,
        container.run_observations.record,
        infer=infer,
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

    async def infer(content: str, instructions: str, observe: ObserveUsage) -> Summary:
        nonlocal calls
        calls += 1
        usage = RuntimeUsage(1, 12, 3, 0, 0, 0, Decimal("0.01"))
        await observe(usage if calls == 1 else replace(usage, cost_usd=None))
        raise RuntimeError("Provider unavailable")

    container = make_container(
        Settings(tmp_path), agent=RecordingAgent(), summary_inference=infer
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
            await connection.execute("DROP TABLE inference_usage")
            await connection.execute("DROP TABLE run_metrics")
            await connection.execute(
                "CREATE TABLE run_usage (run_id TEXT PRIMARY KEY, summary TEXT NOT NULL)"
            )
            await connection.execute(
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
    async with restarted.database.connection() as connection:
        rows = await connection.execute_fetchall(
            "SELECT purpose FROM inference_usage WHERE run_id = ?", (run_id.value,)
        )
        assert {row[0] for row in rows} == {EXECUTION_PURPOSE, RUN_SUMMARY_PURPOSE}

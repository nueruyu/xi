from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from xi.application.run import (
    CodingAgentRequest,
    WorkspaceDiff,
)
from xi.composition import AppContainer, Settings
from xi.domain.run import ModelProfile, RunId
from xi.domain.session import Session, SessionId
from xi.domain.session_job import RunExecution, SessionSummarization
from xi.presentation.api.main import create_app
from xi_config import ModelProfiles, ModelProfileSettings

from .support import (
    DeletionLog,
    RecordingAgent,
    create_environment,
    create_session,
    make_container,
    make_summary_agent,
    wait_completed,
)


def test_model_profiles_show_resolved_coding_defaults(tmp_path: Path) -> None:
    profiles = ModelProfiles(
        low=ModelProfileSettings("openai:gpt-5.4"),
        medium=ModelProfileSettings("openai:custom"),
        high=ModelProfileSettings("openai:custom", reasoning_effort="high"),
    )
    container = AppContainer(Settings(tmp_path, model_profiles=profiles))
    client = TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    )
    response = client.get("/api/model-profiles")
    assert response.status_code == 200
    assert response.json() == [
        {"profile": "low", "model": "openai:gpt-5.4", "reasoning_effort": "low"},
        {"profile": "medium", "model": "openai:custom", "reasoning_effort": None},
        {"profile": "high", "model": "openai:custom", "reasoning_effort": "high"},
    ]


def test_cross_origin_writes_are_rejected_and_follow_ups_are_queued(
    tmp_path: Path,
) -> None:
    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        delete_workspace=DeletionLog().delete,
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        session = create_session(client, create_environment(client))
        url = f"/api/sessions/{session}/messages"
        payload = {"prompt": "Please open a PR"}
        assert (
            client.post(
                url, json={**payload, "publication": "pull_request"}
            ).status_code
            == 422
        )
        assert (
            client.post(
                url, json=payload, headers={"origin": "https://other.test"}
            ).status_code
            == 403
        )
        assert (
            client.post(
                url, json=payload, headers={"origin": "http://localhost"}
            ).status_code
            == 202
        )
        assert client.post(url, json={"prompt": "Follow up"}).status_code == 202
        detail = client.get(f"/api/sessions/{session}").json()
        assert [run["status"] for run in detail["runs"]] == ["queued", "queued"]
        assert [run["prompt"] for run in detail["runs"]] == [
            payload["prompt"],
            "Follow up",
        ]
        assert client.delete(f"/api/sessions/{session}").status_code == 409


async def test_next_run_waits_for_the_current_run_to_release_the_workspace(
    tmp_path: Path,
) -> None:
    import asyncio

    from agent import AgentObserver, AgentRequest
    from pydantic import BaseModel
    from xi.application import environment as environment_app
    from xi.application import run as run_app
    from xi.application import session as session_app

    started = asyncio.Event()
    release = asyncio.Event()
    summarizing = asyncio.Event()
    release_summary = asyncio.Event()
    summarizing_session = asyncio.Event()
    release_session_summary = asyncio.Event()

    class BlockingAgent(RecordingAgent):
        async def run(self, request: CodingAgentRequest) -> None:
            if not self.runs:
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
        summarizing.set()
        await release_summary.wait()
        return {"title": "Worktree inspection", "content": "Inspected the worktree."}

    async def generate_session(
        request: AgentRequest,
        *,
        observer: AgentObserver,
        output_type: type[BaseModel],
        stream_events: bool,
    ) -> dict[str, str]:
        if "title" in output_type.model_fields:
            return {"title": "Worktree"}
        summarizing_session.set()
        await release_session_summary.wait()
        return {"content": "Worktree inspected."}

    agent = BlockingAgent()
    container = make_container(
        Settings(tmp_path),
        agent=agent,
        summary_agent=make_summary_agent(generate),
        session_summary_agent=make_summary_agent(generate_session),
        delete_workspace=DeletionLog().delete,
    )
    await container.database.initialize()
    environment = await container.save_environment.execute(
        environment_app.SaveEnvironmentRequest(
            name="Development", repositories=["example/one"]
        )
    )
    session = await container.create_session.execute(
        session_app.CreateSessionRequest(environment_id=environment.environment.id)
    )
    session_id = session.session.id
    first = await container.send_message.execute(
        session_id, run_app.SendMessageRequest(prompt="Inspect the worktree")
    )

    worker = asyncio.create_task(container.session_job_worker.run())
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        second = await container.send_message.execute(
            session_id,
            run_app.SendMessageRequest(prompt="Open a pull request"),
        )
        detail = await container.get_session.execute(session_id)
        assert [run.id for run in detail.runs] == [first.run.id, second.run.id]
        assert [run.status for run in detail.runs] == ["running", "queued"]
        reserved = await container.session_repository.get(SessionId(session_id))
        assert reserved is not None
        assert reserved.active_run_id == RunId(first.run.id)

        jobs = container.session_jobs.list(SessionId(session_id))
        assert [job.status for job in jobs] == ["running", "queued"]
        release.set()
        await asyncio.wait_for(summarizing.wait(), timeout=5)
        assert container.session_jobs.get(jobs[1].id).status == "queued"
        assert len(agent.runs) == 1
        assert any(
            isinstance(job.operation, SessionSummarization) and job.status == "running"
            for job in container.session_jobs.list(SessionId(session_id))
        )
        release_summary.set()
        await asyncio.wait_for(summarizing_session.wait(), timeout=5)
        assert container.session_jobs.get(jobs[1].id).status == "queued"
        assert len(agent.runs) == 1
        release_session_summary.set()
        for job in jobs:
            result = await container.session_jobs.wait(job.id, timeout=5)
            assert result.status == "completed"
        assert [request.instruction for request in agent.runs] == [
            "Inspect the worktree",
            "Open a pull request",
        ]
        saved = await container.run_repository.get(RunId(first.run.id))
        assert saved is not None and saved.summary is not None
        assert saved.summary.title == "Worktree inspection"
        assert saved.summary.content == "Inspected the worktree."
        assert "Worktree inspection" in agent.runs[1].context
        assert "Inspected the worktree." in agent.runs[1].context
        detail = await container.get_session.execute(session_id)
        assert all(run.status == "completed" for run in detail.runs)
        idle = await container.session_repository.get(SessionId(session_id))
        assert idle is not None and idle.active_run_id is None
    finally:
        release.set()
        release_summary.set()
        release_session_summary.set()
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker


async def test_session_jobs_retry_reservation_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    import sqlite3

    from xi.application import environment as environment_app
    from xi.application import run as run_app
    from xi.application import session as session_app

    agent = RecordingAgent()
    container = make_container(Settings(tmp_path), agent=agent)
    await container.database.initialize()
    environment = await container.save_environment.execute(
        environment_app.SaveEnvironmentRequest(
            name="Development", repositories=["example/one"]
        )
    )
    session = await container.create_session.execute(
        session_app.CreateSessionRequest(environment_id=environment.environment.id)
    )
    session_id = SessionId(session.session.id)
    first = await container.send_message.execute(
        session_id.value, run_app.SendMessageRequest(prompt="First")
    )
    second = await container.send_message.execute(
        session_id.value, run_app.SendMessageRequest(prompt="Second")
    )

    attempted, retrying, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    save = container.session_repository.save

    async def transient_failure(value: Session) -> None:
        if value.active_run_id == RunId(first.run.id):
            if not attempted.is_set():
                attempted.set()
                error = sqlite3.OperationalError("database is busy")
                error.sqlite_errorcode = sqlite3.SQLITE_BUSY
                raise error
            retrying.set()
            await release.wait()
        await save(value)

    monkeypatch.setattr(container.session_repository, "save", transient_failure)

    worker = asyncio.create_task(container.session_job_worker.run())
    try:
        await asyncio.wait_for(retrying.wait(), timeout=5)
        jobs = container.session_jobs.list(session_id)
        assert [job.operation for job in jobs] == [
            RunExecution(RunId(first.run.id)),
            RunExecution(RunId(second.run.id)),
        ]
        assert [job.status for job in jobs] == ["running", "queued"]
        assert not agent.runs
        detail = await container.get_session.execute(session_id.value)
        assert [run.status for run in detail.runs] == ["queued", "queued"]
        assert [event.kind for event in detail.events] == ["queued", "queued"]

        release.set()
        for job in jobs:
            result = await container.session_jobs.wait(job.id, timeout=5)
            assert result.status == "completed"
        assert [request.run_id.value for request in agent.runs] == [
            first.run.id,
            second.run.id,
        ]
    finally:
        release.set()
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker


async def test_cancel_during_reservation_releases_workspace_without_inference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    from xi.application import environment as environment_app
    from xi.application import run as run_app
    from xi.application import session as session_app

    agent = RecordingAgent()
    container = make_container(Settings(tmp_path), agent=agent)
    await container.database.initialize()
    environment = await container.save_environment.execute(
        environment_app.SaveEnvironmentRequest(
            name="Development", repositories=["example/one"]
        )
    )
    session = await container.create_session.execute(
        session_app.CreateSessionRequest(environment_id=environment.environment.id)
    )
    session_id = SessionId(session.session.id)
    queued = await container.send_message.execute(
        session_id.value, run_app.SendMessageRequest(prompt="Do not start inference")
    )
    run_id = RunId(queued.run.id)

    reserved, release = asyncio.Event(), asyncio.Event()
    save = container.session_repository.save

    async def pause_reservation(value: Session) -> None:
        await save(value)
        if value.active_run_id == run_id:
            reserved.set()
            await release.wait()

    monkeypatch.setattr(container.session_repository, "save", pause_reservation)
    task = asyncio.create_task(container.execute_run.execute(session_id, run_id))
    try:
        await asyncio.wait_for(reserved.wait(), timeout=5)
        task.cancel()
        release.set()
        assert await asyncio.wait_for(task, timeout=5) == "interrupted"

        current = await container.run_repository.get(run_id)
        assert current is not None and current.status == "interrupted"
        assert current.needs_summary
        idle = await container.session_repository.get(session_id)
        assert idle is not None and idle.active_run_id is None
        assert not agent.runs
        assert any(
            job.operation == SessionSummarization(run_id)
            for job in container.session_jobs.list(session_id)
        )
    finally:
        release.set()
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def test_session_jobs_recover_queued_runs_after_restart(tmp_path: Path) -> None:
    settings = Settings(tmp_path)
    original = make_container(settings, agent=RecordingAgent())
    with TestClient(
        create_app(original, start_worker=False), base_url="http://localhost"
    ) as client:
        session = create_session(client, create_environment(client))
        path = f"/api/sessions/{session}"
        run_ids = [
            client.post(f"{path}/messages", json=message).json()["run"]["id"]
            for message in (
                {"prompt": "First"},
                {"prompt": "Cancel"},
                {"prompt": "Last", "model_profile": "high"},
            )
        ]
        assert client.post(f"{path}/runs/{run_ids[1]}/cancel").status_code == 204

    agent = RecordingAgent()
    restarted = make_container(settings, agent=agent)
    assert not restarted.session_jobs.list()
    with TestClient(create_app(restarted), base_url="http://localhost") as client:
        wait_completed(client, session)
        detail = client.get(path).json()
        assert [run["status"] for run in detail["runs"]] == [
            "completed",
            "cancelled",
            "completed",
        ]
        assert [run.run_id.value for run in agent.runs] == [run_ids[0], run_ids[2]]
        assert [run["model_profile"] for run in detail["runs"]] == [
            "medium",
            "medium",
            "high",
        ]
        assert client.get(f"{path}/runs/{run_ids[2]}").json()["model_profile"] == "high"
        assert [run.model_profile for run in agent.runs] == [
            ModelProfile.MEDIUM,
            ModelProfile.HIGH,
        ]
        recovered = [
            job.operation
            for job in restarted.session_jobs.list()
            if isinstance(job.operation, RunExecution)
        ]
        assert [operation.run_id.value for operation in recovered] == [
            run_ids[0],
            run_ids[2],
        ]


def test_stop_waits_for_cleanup_and_leaves_queued_run_alone(tmp_path: Path) -> None:
    import asyncio
    from threading import Event

    started, cleaning, release = Event(), Event(), Event()
    deliver, delivered = Event(), Event()

    class StoppableAgent(RecordingAgent):
        async def run(self, request: CodingAgentRequest) -> None:
            if request.instruction == "Start long work":
                started.set()
                assert await asyncio.to_thread(deliver.wait, 5)
                pending = await container.list_pending_instructions.execute(
                    request.run_id
                )
                assert [item.prompt for item in pending] == ["Keep the public API"]
                await container.acknowledge_instruction_delivery.execute(
                    request.run_id, pending[0].id
                )
                await container.acknowledge_instruction_delivery.execute(
                    request.run_id, pending[0].id
                )
                assert not await container.list_pending_instructions.execute(
                    request.run_id
                )
                delivered.set()
                await asyncio.Event().wait()
            return await super().run(request)

    @asynccontextmanager
    async def open_workspace(run_id: RunId, _: Session) -> AsyncGenerator[None]:
        current = await container.run_repository.get(run_id)
        try:
            yield
        finally:
            if (
                current is not None
                and current.initial_instruction.prompt == "Start long work"
            ):
                cleaning.set()
                assert await asyncio.to_thread(release.wait, 5)
                await container.run_observations.record(
                    run_id, WorkspaceDiff("example/one", "+saved")
                )

    agent, workspaces = StoppableAgent(), DeletionLog()
    container = make_container(
        Settings(tmp_path),
        agent=agent,
        delete_workspace=workspaces.delete,
        open_workspace=open_workspace,
    )
    with TestClient(create_app(container), base_url="http://localhost") as client:
        try:
            env = create_environment(client)
            session, other_session = (
                create_session(client, env),
                create_session(client, env),
            )
            path = f"/api/sessions/{session}"
            run = client.post(
                f"{path}/messages", json={"prompt": "Start long work"}
            ).json()["run"]
            assert started.wait(5)
            run_path = f"{path}/runs/{run['id']}"
            follow_up = f"{run_path}/follow-ups"
            assert (
                client.post(
                    f"{follow_up}", json={"prompt": "Push", "publication": "push"}
                ).status_code
                == 422
            )
            assert (
                client.post(
                    f"/api/sessions/{other_session}/runs/{run['id']}/stop"
                ).status_code
                == 404
            )
            assert (
                client.post(
                    follow_up, json={"prompt": "Keep the public API"}
                ).status_code
                == 202
            )
            deliver.set()
            assert delivered.wait(5)
            assert (
                client.post(follow_up, json={"prompt": "Not delivered"}).status_code
                == 202
            )
            queued = client.post(
                f"{path}/messages", json={"prompt": "Next run"}
            ).json()["run"]
            assert (
                client.post(
                    f"{path}/runs/{queued['id']}/follow-ups", json={"prompt": "Not yet"}
                ).status_code
                == 409
            )

            assert client.post(f"{run_path}/stop").status_code == 202
            assert cleaning.wait(5)
            assert client.post(f"{run_path}/stop").status_code == 202
            assert (
                client.post(follow_up, json={"prompt": "Too late"}).status_code == 409
            )
            assert client.delete(path).status_code == 409
            detail = client.get(path).json()
            assert [item["status"] for item in detail["runs"]] == ["stopping", "queued"]
            assert not agent.runs

            release.set()
            wait_completed(client, session)
            detail = client.get(path).json()
            assert [item["status"] for item in detail["runs"]] == [
                "stopped",
                "completed",
            ]
            assert [
                (item["prompt"], item["delivered"])
                for item in detail["runs"][0]["follow_ups"]
            ] == [
                ("Keep the public API", True),
                ("Not delivered", False),
            ]
            kinds = [
                item["kind"] for item in detail["events"] if item["run_id"] == run["id"]
            ]
            assert kinds[-3:] == ["stopping", "diff", "stopped"]
            assert not workspaces.deleted
            assert [executed.run_id.value for executed in agent.runs] == [queued["id"]]
            assert client.post(f"{run_path}/stop").status_code == 202
        finally:
            release.set()
            deliver.set()


def test_stop_during_workspace_finalization_preserves_the_diff(tmp_path: Path) -> None:
    import asyncio
    from threading import Event

    finalizing, release = Event(), Event()

    @asynccontextmanager
    async def open_workspace(run_id: RunId, _: Session) -> AsyncGenerator[None]:
        run = await container.run_repository.get(run_id)
        assert run is not None
        yield
        if run.initial_instruction.prompt == "Edit a file":
            finalizing.set()
            assert await asyncio.to_thread(release.wait, 5)
            await container.run_observations.record(
                run_id, WorkspaceDiff("example/one", "+saved")
            )

    agent = RecordingAgent()
    container = make_container(
        Settings(tmp_path), agent=agent, open_workspace=open_workspace
    )
    with TestClient(create_app(container), base_url="http://localhost") as client:
        try:
            session = create_session(client, create_environment(client))
            path = f"/api/sessions/{session}"
            first = client.post(f"{path}/messages", json={"prompt": "Edit a file"})
            assert first.status_code == 202
            assert finalizing.wait(5)
            run_id = first.json()["run"]["id"]
            assert client.post(f"{path}/runs/{run_id}/stop").status_code == 202
            next_run = client.post(f"{path}/messages", json={"prompt": "Read the edit"})
            assert next_run.status_code == 202
            # Span multiple worker polls while the workspace refuses to close.
            assert not release.wait(0.8)
            detail = client.get(path).json()
            assert [run["status"] for run in detail["runs"]] == ["stopping", "queued"]

            release.set()
            wait_completed(client, session)
            detail = client.get(path).json()
            kinds = [
                event["kind"] for event in detail["events"] if event["run_id"] == run_id
            ]
            assert kinds[-3:] == ["stopping", "diff", "stopped"]
        finally:
            release.set()


def test_cancel_queued_run_does_not_start_it_or_cancel_other_work(
    tmp_path: Path,
) -> None:
    container = AppContainer(Settings(tmp_path))
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        environment = create_environment(client)
        session_id = create_session(client, environment)
        another = create_session(client, environment)
        path = f"/api/sessions/{session_id}"
        first, second = [
            client.post(f"{path}/messages", json={"prompt": prompt}).json()["run"]["id"]
            for prompt in ("Keep", "Cancel")
        ]

        assert (
            client.post(f"/api/sessions/{another}/runs/{second}/cancel").status_code
            == 404
        )
        assert client.post(f"{path}/runs/{second}/cancel").status_code == 204
        assert client.post(f"{path}/runs/{second}/cancel").status_code == 204
        detail = client.get(path).json()
        assert [(run["id"], run["status"]) for run in detail["runs"]] == [
            (first, "queued"),
            (second, "cancelled"),
        ]
        assert [event["kind"] for event in detail["events"]] == [
            "queued",
            "queued",
            "cancelled",
        ]


async def test_instruction_submission_ids_make_retries_safe(tmp_path: Path) -> None:
    import asyncio
    from uuid import uuid4

    import httpx

    started, release = asyncio.Event(), asyncio.Event()

    class BlockingAgent(RecordingAgent):
        async def run(self, request: CodingAgentRequest) -> None:
            started.set()
            await release.wait()
            return await super().run(request)

    container = make_container(Settings(tmp_path), agent=BlockingAgent())
    await container.database.initialize()
    app = create_app(container, start_worker=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost"
    ) as client:
        env = await client.post(
            "/api/environments",
            json={"name": "Testing", "repositories": ["example/one"]},
        )
        created = await client.post(
            "/api/sessions", json={"environment_id": env.json()["environment"]["id"]}
        )
        path = f"/api/sessions/{created.json()['session']['id']}"
        request = {"prompt": "First instruction\n", "submission_id": str(uuid4())}
        first = await client.post(f"{path}/messages", json=request)
        replay = await client.post(f"{path}/messages", json=request)
        assert first.status_code == replay.status_code == 202
        assert replay.json()["run"]["id"] == first.json()["run"]["id"]
        different = await client.post(
            f"{path}/messages", json={**request, "prompt": "Different"}
        )
        assert different.status_code == 409
        different_profile = await client.post(
            f"{path}/messages", json={**request, "model_profile": "high"}
        )
        assert different_profile.status_code == 409

        session_id = SessionId(created.json()["session"]["id"])
        jobs = container.session_jobs.list(session_id)
        assert len(jobs) == 1
        worker = asyncio.create_task(container.session_job_worker.run())
        try:
            await asyncio.wait_for(started.wait(), timeout=5)
            run_id = first.json()["run"]["id"]
            followups = f"{path}/runs/{run_id}/follow-ups"
            assert (await client.post(followups, json=request)).status_code == 409
            followup = {"prompt": "  Live instruction\n", "submission_id": str(uuid4())}
            assert (await client.post(followups, json=followup)).status_code == 202
            release.set()
            result = await container.session_jobs.wait(jobs[0].id, timeout=5)
            assert result.status == "completed"
            assert (await client.post(followups, json=followup)).status_code == 202
            view = (await client.get(path)).json()
            assert len(view["runs"]) == 1
            assert [item["prompt"] for item in view["runs"][0]["follow_ups"]] == [
                "Live instruction"
            ]
            assert (
                sum(event["kind"] == "follow_up_accepted" for event in view["events"])
                == 1
            )
        finally:
            release.set()
            worker.cancel()
            with pytest.raises(asyncio.CancelledError):
                await worker


def test_reads_one_runs_instructions_across_a_terminal_transition(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        path, other = ["/api/sessions/" + create_session(client, env) for _ in range(2)]
        original = "Original line\n" * 1000
        run = client.post(path + "/messages", json={"prompt": original}).json()["run"]
        rid = run["id"]
        url = path + "/runs/" + rid
        assert client.get(url).json() == run
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute("UPDATE runs SET status='running' WHERE id=?", (rid,))
        prompts = ["Keep all\nlines.", "Review again."]
        for prompt in prompts:
            assert (
                client.post(url + "/follow-ups", json={"prompt": prompt}).status_code
                == 202
            )
        follows = client.get(url).json()["follow_ups"]
        assert [f["prompt"] for f in follows] == prompts
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute(
                "UPDATE run_follow_ups SET delivered=1 WHERE instruction_id=?",
                (follows[0]["id"],),
            )
            db.execute("UPDATE runs SET status='interrupted' WHERE id=?", (rid,))
        assert client.get(url).json() == {
            **run,
            "status": "interrupted",
            "follow_ups": [{**follows[0], "delivered": True}, follows[1]],
        }
        assert client.get(other + "/runs/" + rid).status_code == 404
        assert client.get(path + "/runs/missing").status_code == 404


def test_session_and_run_endpoints_retain_usage_after_restart(
    tmp_path: Path,
) -> None:
    from decimal import Decimal

    from xi.application.run import (
        EXECUTION_PURPOSE,
        AgentMetrics,
        InferenceUsageRecord,
        ModelUsage,
    )

    class MeteredAgent(RecordingAgent):
        async def run(self, request: CodingAgentRequest) -> None:
            for n in (1, 2):
                await container.run_observations.record(
                    request.run_id,
                    InferenceUsageRecord(
                        request.run_id.value,
                        EXECUTION_PURPOSE,
                        ModelUsage(
                            n,
                            12 * n,
                            5 * n,
                            n,
                            0,
                            n,
                            Decimal("0.00003") * n,
                        ),
                    ),
                )
                await container.run_observations.record(
                    request.run_id,
                    AgentMetrics(
                        1,
                        peak_context_window_used=n / 10,
                        history_tokens_estimate=(
                            0 if request.instruction == "one" else 1_000
                        )
                        + n * 100,
                    ),
                )
            await super().run(request)

    settings = Settings(tmp_path)
    container = make_container(settings, agent=MeteredAgent())
    with TestClient(create_app(container), base_url="http://localhost") as client:
        session_id = create_session(client, create_environment(client))
        path = f"/api/sessions/{session_id}"
        assert (
            client.post(f"{path}/messages", json={"prompt": "one"}).status_code == 202
        )
        wait_completed(client, session_id)
        assert (
            client.post(f"{path}/messages", json={"prompt": "two"}).status_code == 202
        )
        wait_completed(client, session_id)
        snapshot = client.get(f"{path}/run-page").json()
        assert len(snapshot["runs"]) == 2
        usage = snapshot["runs"][-1]["usage"]
        total = usage["total"]
        assert total["requests"] == 2 and Decimal(total["cost_usd"]) == Decimal(
            "0.00006"
        )
        metrics = snapshot["runs"][-1]["metrics"]
        assert metrics["peak_context_window_used"] == 0.2
        assert metrics["history_tokens_estimate"] == 1_200
        assert snapshot["session_usage"]["missing_runs"] == 0
        totals = snapshot["session_usage"]["recorded"]["total"]
        session_metrics = snapshot["session_usage"]["metrics"]
        assert totals["requests"] == 4 and totals["input_tokens"] == 48
        assert session_metrics["tool_calls"] == 2
        assert session_metrics["peak_context_window_used"] == 0.2
        assert session_metrics["history_tokens_estimate"] == 1_200
        assert Decimal(totals["cost_usd"]) == Decimal("0.00012")
        for endpoint in (
            "searchable-messages",
            "changes",
            "run-list",
            "run-event-page",
        ):
            lightweight = client.get(f"{path}/{endpoint}").json()["runs"]
            assert lightweight
            assert all(
                "usage" not in run and "metrics" not in run for run in lightweight
            )

    with TestClient(
        create_app(
            make_container(settings, agent=RecordingAgent()), start_worker=False
        ),
        base_url="http://localhost",
    ) as client:
        assert client.get(path).json()["session_usage"] == snapshot["session_usage"]
        restored = client.get(f"{path}/runs/{snapshot['runs'][-1]['id']}").json()
        assert restored["usage"] == usage
        assert restored["metrics"] == metrics

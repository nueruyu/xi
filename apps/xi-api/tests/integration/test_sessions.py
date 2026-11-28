import json
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager, nullcontext
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from xi_api._composition import AppContainer, Settings
from xi_api.main import create_app
from xi_core.application.run import (
    CodingAgent,
    InferenceRequest,
    RunDiff,
    RunObservation,
    ToolCall,
    ToolOutput,
    ToolProgress,
    WorkspaceDiff,
)
from xi_core.application.session import SessionTimelineEntry, SessionView
from xi_core.domain.run import RunId
from xi_core.domain.session import Session, SessionId


class _Agent(CodingAgent):
    def __init__(self) -> None:
        self.runs: list[InferenceRequest] = []

    async def infer(self, request: InferenceRequest) -> str:
        self.runs.append(request)
        return f"Completed with {len(request.previous_runs)} previous runs."


def _test_container(
    settings: Settings,
    *,
    agent: CodingAgent,
    delete_workspace: Callable[[SessionId], Awaitable[None]] | None = None,
    delete_model_history: Callable[[SessionId], Awaitable[None]] | None = None,
    open_workspace: Callable[
        [RunId, Session], AbstractAsyncContextManager[None]
    ] = lambda _run, _session: nullcontext(),
) -> AppContainer:
    return AppContainer(
        settings,
        agent=agent,
        delete_workspace=delete_workspace,
        delete_model_history=delete_model_history,
        open_workspace=open_workspace,
    )


class _DeletionLog:
    def __init__(self) -> None:
        self.deleted: list[str] = []

    async def delete(self, session_id: SessionId) -> None:
        self.deleted.append(session_id.value)


def _environment(client: TestClient) -> str:
    response = client.post(
        "/api/environments",
        json={
            "name": "Development",
            "image": "python:3.11",
            "repositories": ["https://github.com/Example/One.git", "example/two"],
        },
    )
    assert response.status_code == 201, response.text
    return str(response.json()["environment"]["id"])


def _session(client: TestClient, environment: str) -> str:
    response = client.post(
        "/api/sessions", json={"environment_id": environment, "title": "First"}
    )
    assert response.status_code == 201, response.text
    return str(response.json()["session"]["id"])


@pytest.mark.parametrize("title", [{}, {"title": ""}, {"title": "   "}])
def test_create_session_defaults_blank_or_omitted_title(
    tmp_path: Path, title: dict[str, str]
) -> None:
    container = _test_container(
        Settings(tmp_path), agent=_Agent(), delete_workspace=_DeletionLog().delete
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        response = client.post(
            "/api/sessions", json={"environment_id": _environment(client), **title}
        )
        assert response.status_code == 201, response.text
        session = response.json()["session"]
        assert session["title"] == "New session"
        assert (
            client.get(f"/api/sessions/{session['id']}").json()["session"]["title"]
            == "New session"
        )


def test_session_rename_keeps_queued_work_and_survives_restart(tmp_path: Path) -> None:
    def app():
        return create_app(
            _test_container(
                Settings(tmp_path),
                agent=_Agent(),
                delete_workspace=_DeletionLog().delete,
            ),
            start_worker=False,
        )

    with TestClient(app(), base_url="http://localhost") as client:
        sid = _session(client, _environment(client))
        path = f"/api/sessions/{sid}"
        run = client.post(path + "/messages", json={"prompt": "Keep this task"}).json()[
            "run"
        ]
        assert client.patch(path, json={"title": "   "}).status_code == 422
        updated = client.patch(path, json={"title": "  Parser tests  "})
        assert updated.status_code == 200 and updated.json()["title"] == "Parser tests"
        assert (
            client.patch("/api/sessions/absent", json={"title": "Missing"}).status_code
            == 404
        )
    with TestClient(app(), base_url="http://localhost") as client:
        assert (
            client.get("/api/sessions").json()["sessions"][0]["title"] == "Parser tests"
        )
        detail = client.get(path).json()
        assert detail["session"]["id"] == sid and detail["runs"] == [run]


def _wait_completed(client: TestClient, session: str) -> None:
    deadline = monotonic() + 5
    while monotonic() < deadline:
        response = client.get(f"/api/sessions/{session}")
        assert response.status_code == 200
        if response.json()["runs"][-1]["status"] == "completed":
            return
        sleep(0.05)
    raise AssertionError("The worker did not complete the run.")


def test_session_preserves_runs_and_owns_workspace_and_history(tmp_path: Path) -> None:
    agent, workspaces, history = _Agent(), _DeletionLog(), _DeletionLog()
    container = _test_container(
        Settings(tmp_path),
        agent=agent,
        delete_workspace=workspaces.delete,
        delete_model_history=history.delete,
    )
    with TestClient(create_app(container), base_url="http://localhost") as client:
        environment = _environment(client)
        session = _session(client, environment)
        assert not agent.runs
        assert client.get(f"/api/sessions/{session}").json()["session"][
            "repositories"
        ] == ["example/one", "example/two"]
        response = client.put(
            f"/api/environments/{environment}",
            json={
                "name": "Renamed",
                "image": "alpine",
                "repositories": ["example/three"],
            },
        )
        assert response.status_code == 200

        for prompt in (
            "Implement the change without a PR",
            "PR \u307e\u3067\u4f5c\u3063\u3066",
        ):
            response = client.post(
                f"/api/sessions/{session}/messages", json={"prompt": prompt}
            )
            assert response.status_code == 202
            assert "publication" not in response.json()["run"]
            _wait_completed(client, session)
        assert client.get(f"/api/sessions/{session}/publication-approvals").json() == {
            "pending": [],
            "grants": [],
        }
        assert agent.runs[1].repositories == ("example/one", "example/two")

    restarted = _test_container(
        Settings(tmp_path),
        agent=agent,
        delete_workspace=workspaces.delete,
        delete_model_history=history.delete,
    )
    with TestClient(create_app(restarted), base_url="http://localhost") as client:
        detail = client.get(f"/api/sessions/{session}").json()
        assert [r["status"] for r in detail["runs"]] == ["completed", "completed"]
        assert detail["events"][-1]["text"] == "Completed with 1 previous runs."
        assert client.delete(f"/api/sessions/{session}").status_code == 204
        assert client.get(f"/api/sessions/{session}").status_code == 404
        assert history.deleted == [session]
        assert workspaces.deleted == [session]


def test_cross_origin_writes_are_rejected_and_follow_ups_are_queued(
    tmp_path: Path,
) -> None:
    container = _test_container(
        Settings(tmp_path), agent=_Agent(), delete_workspace=_DeletionLog().delete
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        session = _session(client, _environment(client))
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


def test_invalid_repository_does_not_create_environment(tmp_path: Path) -> None:
    container = AppContainer(Settings(tmp_path))
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        response = client.post(
            "/api/environments",
            json={
                "name": "Not allowed",
                "repositories": ["https://not-github.test/example/repo"],
            },
        )
        assert response.status_code == 422
        assert client.get("/api/environments").json() == {"environments": []}


async def test_sse_resumes_after_saved_event(tmp_path: Path) -> None:
    import asyncio
    import socket

    import httpx
    import uvicorn
    from xi_core.application import environment as environment_app
    from xi_core.application import run as run_app
    from xi_core.application import session as session_app

    container = _test_container(
        Settings(tmp_path), agent=_Agent(), delete_workspace=_DeletionLog().delete
    )
    with socket.socket() as bound:
        bound.bind(("127.0.0.1", 0))
        port = int(bound.getsockname()[1])
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(container, start_worker=False), log_level="warning"
            )
        )
        task = asyncio.create_task(server.serve(sockets=[bound]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    await asyncio.sleep(0.01)

                env = await container.save_environment.execute(
                    environment_app.SaveEnvironmentRequest(
                        name="Code", repositories=["example/one"]
                    )
                )
                session = await container.create_session.execute(
                    session_app.CreateSessionRequest(environment_id=env.environment.id)
                )
                identifier = session.session.id
                run = await container.send_message.execute(
                    identifier, run_app.SendMessageRequest(prompt="Inspect the repo.")
                )
                queue = await container.list_session_events.execute(identifier, 0)
                cursor = queue.events[0].id
                async with container.database.transaction_scope():
                    await container.record_observation(
                        RunObservation(
                            RunId(run.run.id), ToolCall("shell", "{}", "call-one")
                        )
                    )

                async with httpx.AsyncClient(trust_env=False) as client:
                    async with client.stream(
                        "GET",
                        f"http://127.0.0.1:{port}/api/sessions/{identifier}/events",
                        headers={"last-event-id": str(cursor)},
                    ) as response:
                        assert response.status_code == 200
                        lines = response.aiter_lines()
                        assert await anext(lines) == f"id: {cursor + 1}"
                        assert await anext(lines) == "event: activity"
                        activity = await anext(lines)
                        assert '"kind":"tool_call"' in activity
                        assert '"tool_call_id":"call-one"' in activity
                        assert '"observed_at":"' in activity
                        assert await anext(lines) == ""
                        for tail in ("first line", "latest line"):
                            await container.observe_run.execute(
                                RunId(run.run.id),
                                ToolProgress(
                                    "shell",
                                    "call-one",
                                    json.dumps({"stdout": tail, "stderr": "waiting"}),
                                ),
                            )
                            remaining = await container.list_session_events.execute(
                                identifier, cursor + 1
                            )
                            assert len(remaining.events) == 1
                            progress = remaining.events[0]
                            assert progress.kind == "tool_progress" and tail in (
                                progress.detail or ""
                            )
                            assert await anext(lines) == f"id: {progress.id}"
                            assert await anext(lines) == "event: activity"
                            assert '"kind":"tool_progress"' in await anext(lines)
                            assert await anext(lines) == ""
                        await container.observe_run.execute(
                            RunId(run.run.id), ToolOutput("shell", "done", "call-one")
                        )
                        finished = await container.list_session_events.execute(
                            identifier, cursor
                        )
                        assert [event.kind for event in finished.events] == [
                            "tool_call",
                            "tool_result",
                        ]
        finally:
            server.should_exit = True
            await task


async def test_next_run_waits_for_the_current_run_to_release_the_workspace(
    tmp_path: Path,
) -> None:
    import asyncio

    from xi_core.application import environment as environment_app
    from xi_core.application import run as run_app
    from xi_core.application import session as session_app

    started = asyncio.Event()
    release = asyncio.Event()

    class BlockingAgent(_Agent):
        async def infer(self, request: InferenceRequest) -> str:
            if not self.runs:
                started.set()
                await release.wait()
            return await super().infer(request)

    agent = BlockingAgent()
    container = _test_container(
        Settings(tmp_path), agent=agent, delete_workspace=_DeletionLog().delete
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

    from sqlite3 import IntegrityError

    async with container.database.connection() as connection:
        await connection.execute(
            """CREATE TRIGGER reject_workspace_reservation
               BEFORE UPDATE OF active_run_id ON sessions
               BEGIN SELECT RAISE(ABORT, 'Test reservation write failure'); END"""
        )
    with pytest.raises(IntegrityError, match="reservation write failure"):
        await container.begin_next_run.execute()
    async with container.database.connection() as connection:
        await connection.execute("DROP TRIGGER reject_workspace_reservation")
    view = await container.session_query_service.detail(SessionId(session_id))
    assert view is not None and isinstance(view.session, SessionView)
    assert all(isinstance(entry, SessionTimelineEntry) for entry in view.timeline)
    assert (
        await container.session_query_service.timeline_after(
            SessionId(session_id), 9999
        )
        == []
    )
    assert (
        await container.session_query_service.timeline_after(SessionId("missing"), 0)
        is None
    )
    events = (await container.get_session.execute(session_id)).events
    assert [event.kind for event in events] == ["queued"]

    idle = await container.session_repository.get(SessionId(session_id))
    assert idle is not None and idle.active_run_id is None
    queued = await container.run_repository.get(RunId(first.run.id))
    assert queued is not None and queued.status == "queued"

    first_start = await container.begin_next_run.execute()
    assert first_start is not None
    executing = asyncio.create_task(container.perform_run.execute(first_start))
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
        assert await container.begin_next_run.execute() is None
    finally:
        release.set()
        output = await executing

    assert output is not None
    await container.finish_run.execute(first_start.run.id, "completed", output)
    second_start = await container.begin_next_run.execute()
    assert second_start is not None
    second_output = await container.perform_run.execute(second_start)
    assert second_output is not None
    await container.finish_run.execute(second_start.run.id, "completed", second_output)
    assert [request.instruction for request in agent.runs] == [
        "Inspect the worktree",
        "Open a pull request",
    ]
    assert len({request.run_id.value for request in agent.runs}) == 2
    detail = await container.get_session.execute(session_id)
    assert all(run.status == "completed" for run in detail.runs)
    assert (
        await container.run_repository.get(first_start.run.id)
    ) == first_start.run.finish("completed", output)
    idle = await container.session_repository.get(SessionId(session_id))
    assert idle is not None and idle.active_run_id is None


@pytest.mark.parametrize("legacy_status", ["completed", "running", "stopping"])
def test_existing_runs_and_activity_survive_the_instruction_migration(
    tmp_path: Path,
    legacy_status: str,
) -> None:
    from contextlib import closing
    from sqlite3 import connect

    with closing(connect(tmp_path / "xi.sqlite3")) as db:
        db.executescript("""
            CREATE TABLE environments (id TEXT PRIMARY KEY, name TEXT, image TEXT, repositories TEXT);
            CREATE TABLE sessions (id TEXT PRIMARY KEY, environment_id TEXT REFERENCES environments(id),
                name TEXT, image TEXT, repositories TEXT, title TEXT, created_at TEXT, deleting INTEGER);
            CREATE TABLE runs (id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                prompt TEXT NOT NULL, publication TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL);
            CREATE UNIQUE INDEX one_active_run_per_session ON runs(session_id)
                WHERE status IN ('queued', 'running');
            CREATE TABLE run_events (id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE, kind TEXT NOT NULL,
                text TEXT NOT NULL, detail TEXT, repository TEXT);
            INSERT INTO environments VALUES ('env', 'Development', 'python', '["example/one"]');
            INSERT INTO sessions VALUES ('session', 'env', 'Development', 'python', '["example/one"]',
                'Work', '2026-01-01T00:00:00Z', 0);
            INSERT INTO runs VALUES ('old', 'session', 'Check the repository', 'none', 'completed',
                '2026-01-01T00:00:00Z');
            INSERT INTO run_events VALUES (42, 'old', 'text', 'Verified.', NULL, NULL);
        """)
        db.execute("UPDATE runs SET status = ? WHERE id = 'old'", (legacy_status,))
        db.commit()
    container = _test_container(
        Settings(tmp_path), agent=_Agent(), delete_workspace=_DeletionLog().delete
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        previous = client.get("/api/sessions/session").json()
        assert previous["runs"][0]["id"] == "old"
        assert previous["runs"][0]["prompt"] == "Check the repository"
        assert previous["events"][0]["id"] == 42
        assert previous["events"][0]["text"] == "Verified."
        for prompt in ("First follow-up", "Second follow-up"):
            assert (
                client.post(
                    "/api/sessions/session/messages", json={"prompt": prompt}
                ).status_code
                == 202
            )
        current = client.get("/api/sessions/session").json()
        recovered_status = (
            "completed" if legacy_status == "completed" else "interrupted"
        )
        assert [run["status"] for run in current["runs"]] == [
            recovered_status,
            "queued",
            "queued",
        ]
        expected_ids = (
            [42, 43, 44] if legacy_status == "completed" else [42, 43, 44, 45]
        )
        assert [event["id"] for event in current["events"]] == expected_ids
        if legacy_status != "completed":
            assert current["events"][1]["kind"] == "interrupted"

    with closing(connect(tmp_path / "xi.sqlite3")) as db:
        assert db.execute("SELECT active_run_id FROM sessions").fetchone() == (None,)


def test_stop_waits_for_cleanup_and_leaves_queued_run_alone(tmp_path: Path) -> None:
    import asyncio
    from threading import Event

    started, cleaning, release = Event(), Event(), Event()
    deliver, delivered = Event(), Event()

    class StoppableAgent(_Agent):
        async def infer(self, request: InferenceRequest) -> str:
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
            return await super().infer(request)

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
                await container.observe_run.execute(
                    run_id, WorkspaceDiff("example/one", "+saved")
                )

    agent, workspaces = StoppableAgent(), _DeletionLog()
    container = _test_container(
        Settings(tmp_path),
        agent=agent,
        delete_workspace=workspaces.delete,
        open_workspace=open_workspace,
    )
    with TestClient(create_app(container), base_url="http://localhost") as client:
        try:
            env = _environment(client)
            session, other_session = _session(client, env), _session(client, env)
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
            _wait_completed(client, session)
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


def test_publication_approvals_survive_reconnect_not_restart_and_stop_cancels_pending(
    tmp_path: Path,
) -> None:
    from contextlib import closing
    from sqlite3 import connect

    from xi_core.application.publication import (
        PublicationCandidate,
        PublicationDiff,
        PublicationGateway,
        PublishChanges,
        PullRequestLink,
    )
    from xi_core.domain.publication import (
        PublicationProposal,
        PublicationTarget,
        PullRequestProposal,
    )

    class PublicationAdapter(PublicationGateway):
        def __init__(self, container: AppContainer) -> None:
            self._container = container

        async def candidate(
            self, run_id: RunId, repository: str
        ) -> PublicationCandidate:
            run = await self._container.run_repository.get(run_id)
            assert run is not None
            return PublicationCandidate(
                PublicationTarget(repository, f"xi/session-{run.session_id.value}"),
                "a" * 40,
                "main",
                already_pushed=True,
            )

        async def push(self, run_id: RunId, proposal: PublicationProposal) -> str:
            return proposal.commit

        async def open_pull_request(
            self, run_id: RunId, proposal: PullRequestProposal
        ) -> PullRequestLink:
            return PullRequestLink(
                "https://github.com/example/one/pull/1", proposal.title
            )

    class PublishingAgent(_Agent):
        publish: PublishChanges

        async def infer(self, request: InferenceRequest) -> str:
            if request.instruction == "inspect":
                return "Inspected."
            result = await self.publish.open_pull_request(
                request.run_id, "example/one", "Review changes", "Notes"
            )
            if result is not None and request.instruction == "fail after publication":
                raise RuntimeError("Model did not finish.")
            return "Finished."

    def publishing_container(path: Path) -> AppContainer:
        agent = PublishingAgent()

        async def read_diff(
            run_id: RunId, proposal: PublicationProposal
        ) -> PublicationDiff:
            assert run_id.value
            assert proposal.target.repository == "example/one"
            assert proposal.commit == "a" * 40
            return PublicationDiff("b" * 40, "+Review this committed change.")

        container = AppContainer(
            Settings(path),
            agent=agent,
            open_workspace=lambda _run, _session: nullcontext(),
            read_publication_diff=read_diff,
        )
        agent.publish = PublishChanges(
            container.run_repository,
            PublicationAdapter(container),
            container.publication_authorization,
            container.record_publication,
            container.transaction_scope,
        )
        return container

    def wait_for(client: TestClient, path: str, status: str) -> None:
        deadline = monotonic() + 5
        while monotonic() < deadline:
            if client.get(path).json()["runs"][-1]["status"] == status:
                return
            sleep(0.025)
        pytest.fail(f"The run did not become {status}.")

    def pending_id(client: TestClient, path: str) -> str:
        deadline = monotonic() + 5
        while monotonic() < deadline:
            pending = client.get(path).json()["pending"]
            if pending:
                assert pending[0]["commit"] == "a" * 40
                assert pending[0]["title"] == "Review changes"
                return str(pending[0]["id"])
            sleep(0.025)
        pytest.fail("The agent did not request publication.")

    container = publishing_container(tmp_path)
    with TestClient(create_app(container), base_url="http://localhost") as client:
        environment = _environment(client)
        session = _session(client, environment)
        other = _session(client, environment)
        path = f"/api/sessions/{session}"
        approval_path = f"{path}/publication-approvals"
        other_path = f"/api/sessions/{other}"

        assert (
            client.post(
                f"{path}/messages", json={"prompt": "fail after publication"}
            ).status_code
            == 202
        )
        approval_id = pending_id(client, approval_path)
        session_cards = {
            item["id"]: item for item in client.get("/api/sessions").json()["sessions"]
        }
        assert session_cards[session]["work_state"] == "approval"
        assert session_cards[other]["work_state"] is None
        run_views = client.get(f"{path}/runs").json()
        assert list(run_views) == ["runs"]
        assert run_views["runs"][0]["status"] == "running"
        diff_path = f"{approval_path}/{approval_id}/diff"
        assert client.get(diff_path).json() == {
            "base_commit": "b" * 40,
            "commit": "a" * 40,
            "patch": "+Review this committed change.",
        }
        assert (
            client.get(
                f"{other_path}/publication-approvals/{approval_id}/diff"
            ).status_code
            == 404
        )
        assert pending_id(client, approval_path) == approval_id
        assert any(
            item["kind"] == "approval_requested"
            for item in client.get(path).json()["events"]
        )
        assert not any(
            item["kind"] == "pull_request" for item in client.get(path).json()["events"]
        )
        assert (
            client.post(
                f"{other_path}/messages", json={"prompt": "inspect"}
            ).status_code
            == 202
        )
        wait_for(client, other_path, "completed")
        assert (
            client.post(
                f"{other_path}/publication-approvals/{approval_id}",
                json={"decision": "once"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "session"}
            ).status_code
            == 204
        )
        wait_for(client, path, "failed")
        assert client.get(diff_path).status_code == 404
        grants = client.get(approval_path).json()["grants"]
        assert grants == [
            {
                "action": "pull_request",
                "repository": "example/one",
                "branch": f"xi/session-{session}",
            }
        ]
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "once"}
            ).status_code
            == 404
        )

        assert (
            client.post(
                f"{path}/messages", json={"prompt": "publish again"}
            ).status_code
            == 202
        )
        wait_for(client, path, "completed")
        assert client.get(approval_path).json()["pending"] == []
        assert client.post(f"{approval_path}/revoke", json=grants[0]).status_code == 204
        assert client.get(approval_path).json()["grants"] == []

        run_id = client.post(
            f"{path}/messages", json={"prompt": "stop before approval"}
        ).json()["run"]["id"]
        approval_id = pending_id(client, approval_path)
        assert client.post(f"{path}/runs/{run_id}/stop").status_code == 202
        wait_for(client, path, "stopped")
        assert client.get(approval_path).json()["pending"] == []
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "once"}
            ).status_code
            == 404
        )

        assert (
            client.post(
                f"{path}/messages", json={"prompt": "publish for this session"}
            ).status_code
            == 202
        )
        approval_id = pending_id(client, approval_path)
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "session"}
            ).status_code
            == 204
        )
        wait_for(client, path, "completed")
        assert client.get(approval_path).json()["grants"] == grants

    restarted = publishing_container(tmp_path)
    with TestClient(create_app(restarted), base_url="http://localhost") as client:
        assert client.get(approval_path).json() == {"pending": [], "grants": []}
        assert (
            client.post(
                f"{path}/messages", json={"prompt": "deny publication"}
            ).status_code
            == 202
        )
        approval_id = pending_id(client, approval_path)
        assert (
            client.post(
                f"{approval_path}/{approval_id}", json={"decision": "deny"}
            ).status_code
            == 204
        )
        wait_for(client, path, "completed")
        assert (
            sum(
                event["kind"] == "pull_request"
                for event in client.get(path).json()["events"]
            )
            == 3
        )

    with closing(connect(tmp_path / "xi.sqlite3")) as database:
        assert database.execute(
            "SELECT r.status, p.commit_sha, p.pull_request_url FROM run_publications p "
            "JOIN runs r ON p.run_id = r.id WHERE p.action = 'pull_request' ORDER BY p.id"
        ).fetchall() == [
            (status, "a" * 40, "https://github.com/example/one/pull/1")
            for status in ("failed", "completed", "completed")
        ]


def test_legacy_run_grant_is_removed_without_losing_the_instruction(
    tmp_path: Path,
) -> None:
    from contextlib import closing
    from sqlite3 import connect

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        session = _session(client, _environment(client))
        path = f"/api/sessions/{session}"
        run_id = client.post(f"{path}/messages", json={"prompt": "Old request"}).json()[
            "run"
        ]["id"]

    with closing(connect(tmp_path / "xi.sqlite3")) as database:
        database.execute(
            "ALTER TABLE instructions ADD COLUMN publication TEXT NOT NULL DEFAULT 'pull_request'"
        )
        database.commit()

    restarted = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(restarted, start_worker=False), base_url="http://localhost"
    ) as client:
        [queued] = client.get(path).json()["runs"]
        assert queued["id"] == run_id and queued["prompt"] == "Old request"
        assert queued["status"] == "queued" and "publication" not in queued
        assert client.get(f"{path}/publication-approvals").json() == {
            "pending": [],
            "grants": [],
        }
        assert (
            client.post(f"{path}/messages", json={"prompt": "New request"}).status_code
            == 202
        )

    with closing(connect(tmp_path / "xi.sqlite3")) as database:
        assert "publication" not in [
            row[1] for row in database.execute("PRAGMA table_info(instructions)")
        ]


def test_cancel_queued_run_does_not_start_it_or_cancel_other_work(
    tmp_path: Path,
) -> None:
    container = AppContainer(Settings(tmp_path))
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        environment = _environment(client)
        session_id = _session(client, environment)
        another = _session(client, environment)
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
    from uuid import uuid4

    import httpx

    container = AppContainer(Settings(tmp_path))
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
        request = {"prompt": "First instruction", "submission_id": str(uuid4())}
        first = await client.post(f"{path}/messages", json=request)
        replay = await client.post(f"{path}/messages", json=request)
        assert first.status_code == replay.status_code == 202
        assert replay.json()["run"]["id"] == first.json()["run"]["id"]
        different = await client.post(
            f"{path}/messages", json={**request, "prompt": "Different"}
        )
        assert different.status_code == 409

        started = await container.begin_next_run.execute()
        assert started is not None
        followups = f"{path}/runs/{started.run.id.value}/follow-ups"
        assert (await client.post(followups, json=request)).status_code == 409
        followup = {"prompt": "Live instruction", "submission_id": str(uuid4())}
        assert (await client.post(followups, json=followup)).status_code == 202
        await container.finish_run.execute(started.run.id, "completed", "Done")
        assert (await client.post(followups, json=followup)).status_code == 202
        view = (await client.get(path)).json()
        assert len(view["runs"]) == 1
        assert [item["prompt"] for item in view["runs"][0]["follow_ups"]] == [
            "Live instruction"
        ]
        assert (
            sum(event["kind"] == "follow_up_accepted" for event in view["events"]) == 1
        )


async def test_session_uses_saved_network_hosts_at_creation(tmp_path: Path) -> None:
    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        offline = _session(client, env)
        fields = {"name": "Python tools", "repositories": ["example/one"]}
        invalid = client.put(
            f"/api/environments/{env}",
            json={**fields, "https_hosts": ["*.example.org"]},
        )
        assert invalid.status_code == 422
        response = client.put(
            f"/api/environments/{env}",
            json={**fields, "https_hosts": ["PyPI.org", "files.pythonhosted.org"]},
        )
        assert response.json()["environment"]["https_hosts"] == [
            "pypi.org",
            "files.pythonhosted.org",
        ]
        online = _session(client, env)
    first = await container.session_repository.get(SessionId(offline))
    second = await container.session_repository.get(SessionId(online))
    assert first and first.environment.https_hosts == ()
    assert second and second.environment.https_hosts == (
        "pypi.org",
        "files.pythonhosted.org",
    )


def test_deferred_patch_bodies_are_scoped_to_the_session(tmp_path: Path) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        sid, other = _session(client, env), _session(client, env)
        path = f"/api/sessions/{sid}"
        rid = client.post(path + "/messages", json={"prompt": "Review"}).json()["run"][
            "id"
        ]
        patch = "+Long patch line\n" * 4500
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.executemany(
                "INSERT INTO run_events(run_id, kind, text, detail, repository) VALUES (?, ?, ?, ?, ?)",
                [
                    (rid, "diff", patch, None, "example/one"),
                    (rid, "run_diff", "", "workspace", "example/one"),
                    (rid, "diff_unavailable", "Missing baseline", None, "example/two"),
                ],
            )
        full = client.get(path)
        compact = client.get(path + "?defer_patches=true")
        assert len(full.content) - len(compact.content) > len(patch)
        events = compact.json()["events"]
        assert [e["id"] for e in events] == [e["id"] for e in full.json()["events"]]
        change, alias, unavailable = events[-3:]
        assert change["text"] == "" and change["detail"] == "deferred"
        assert (
            alias["detail"] == "workspace" and unavailable["text"] == "Missing baseline"
        )
        suffix = f"/patches/{change['id']}"
        assert client.get(path + suffix).json() == patch
        assert client.get(f"/api/sessions/{other}" + suffix).status_code == 404
        assert client.get(path + f"/patches/{events[0]['id']}").status_code == 404


def test_run_history_selects_one_run_and_show_omits_events(tmp_path: Path) -> None:
    import asyncio

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        path = "/api/sessions/" + _session(client, env)
        other = "/api/sessions/" + _session(client, env)
        assert client.get(path + "/run-history").json()["runs"] == []
        runs = [
            client.post(path + "/messages", json={"prompt": prompt}).json()["run"]
            for prompt in ("First", "Second")
        ]
        compact = client.get(path + "?include_events=false").json()
        assert compact["runs"] == runs and compact["events"] == []
        for i, params in [(0, {"run_id": runs[0]["id"]}), (1, {})]:
            history = client.get(path + "/run-history", params=params).json()
            assert history["runs"] == [runs[i]]
            assert [e["run_id"] for e in history["events"]] == [runs[i]["id"]]
            next_page = client.get(
                path + "/run-history",
                params={**params, "cursor": history["events"][-1]["id"]},
            ).json()
            assert next_page["runs"] == history["runs"] and next_page["events"] == []
            page = asyncio.run(
                container.list_session_events.execute(
                    compact["session"]["id"],
                    0,
                    run_id=runs[i]["id"],
                )
            )
            assert [e.model_dump() for e in page.events] == history["events"]
        foreign = client.get(
            other + "/run-history", params={"run_id": runs[0]["id"]}
        ).json()
        assert foreign["runs"] == [] and foreign["events"] == []


def test_compact_tool_results_preserve_exit_code_and_load_exact_output(
    tmp_path: Path,
) -> None:
    import asyncio
    import json
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        sid, other = _session(client, env), _session(client, env)
        path = f"/api/sessions/{sid}"
        rid = client.post(path + "/messages", json={"prompt": "Check"}).json()["run"][
            "id"
        ]
        large = "result\n" * 2000
        shell = json.dumps({"exit_code": 17, "stdout": large, "stderr": "broken"})
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.executemany(
                "INSERT INTO run_events(run_id, kind, text, detail) VALUES (?, 'tool_result', ?, ?)",
                [
                    (rid, "shell", shell),
                    (rid, "read_file", large),
                    (rid, "shell", large),
                    (rid, "shell", json.dumps(shell)),
                    (rid, "read_file", "small"),
                ],
            )
        full = client.get(path).json()["events"]
        compact = client.get(path + "?compact=true").json()["events"]
        assert compact[1]["detail_deferred"] and json.loads(compact[1]["detail"]) == {
            "exit_code": 17
        }
        assert compact[2]["detail_deferred"] and compact[2]["detail"] is None
        assert compact[3:] == full[3:]
        for item, original in zip(compact[1:3], full[1:3], strict=True):
            suffix = f"/events/{item['id']}"
            assert client.get(path + suffix).json() == original
            assert client.get(f"/api/sessions/{other}" + suffix).status_code == 404
        streamed = asyncio.run(
            container.list_session_events.execute(sid, 0, compact=True)
        )
        assert [e.model_dump() for e in streamed.events] == compact
        page = client.get(path + "/activity", params={"cursor": compact[1]["id"]})
        assert page.json()["events"] == compact[2:]


def test_second_server_cannot_recover_another_servers_running_work(
    tmp_path: Path,
) -> None:
    settings = Settings(tmp_path)

    def app():
        return create_app(_test_container(settings, agent=_Agent()), start_worker=False)

    with TestClient(app(), base_url="http://localhost") as first:
        path = "/api/sessions/" + _session(first, _environment(first))
        run = first.post(
            path + "/messages", json={"prompt": "Continue working"}
        ).json()["run"]
        import sqlite3

        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute("UPDATE runs SET status = 'running' WHERE id = ?", (run["id"],))
            db.execute(
                "UPDATE sessions SET active_run_id = ? WHERE id = ?",
                (run["id"], path.rsplit("/", 1)[-1]),
            )
        with pytest.raises(RuntimeError, match="Another xi API process"):
            with TestClient(app(), base_url="http://localhost"):
                pytest.fail("A second server entered its lifespan")
        assert first.get(path + "/runs").json()["runs"][0]["status"] == "running"
    with TestClient(app(), base_url="http://localhost") as replacement:
        assert (
            replacement.get(path + "/runs").json()["runs"][0]["status"] == "interrupted"
        )


def test_compact_timeline_preserves_unique_messages_and_the_last_cursor(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/sessions/" + _session(client, _environment(client))
        first, second = [
            client.post(path + "/messages", json={"prompt": prompt}).json()["run"]["id"]
            for prompt in ("First", "Second")
        ]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.executemany(
                "INSERT INTO run_events(run_id, kind, text) VALUES (?, ?, ?)",
                [
                    (first, "text", "Working on it"),
                    (first, "text", "Answer"),
                    (second, "text", "Answer"),
                ],
            )
        before = client.get(path + "?compact=true").json()["events"]
        assert [e["text"] for e in before[-3:]] == ["Working on it", "Answer", "Answer"]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute(
                "UPDATE runs SET status='completed', outcome_text='Answer' WHERE id=?",
                (first,),
            )
        full = client.get(path).json()["events"]
        compact = client.get(path + "?compact=true").json()["events"]
        assert [e["id"] for e in compact] == [
            e["id"] for e in full if e["id"] != before[-2]["id"]
        ]
        assert compact[-1] == full[-1]
        assert (
            client.get(path + "/activity", params={"cursor": before[-3]["id"]}).json()[
                "events"
            ]
            == compact[-2:]
        )
        assert client.get(path + f"/events/{before[-2]['id']}").json() == before[-2]


def test_compact_patch_inputs_expand_to_the_original_arguments(tmp_path: Path) -> None:
    import json
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/sessions/" + _session(client, _environment(client))
        rid = client.post(path + "/messages", json={"prompt": "Edit"}).json()["run"][
            "id"
        ]
        args = json.dumps({"repository": "example/one", "patch": "+line\n" * 4500})
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.executemany(
                "INSERT INTO run_events(run_id, kind, text, detail) VALUES (?, 'tool_call', ?, ?)",
                [
                    (rid, "apply_patch", args),
                    (rid, "apply_patch", args[:5000]),
                    (rid, "apply_patch", json.dumps(args)),
                    (rid, "shell", args),
                    (rid, "apply_patch", "{}"),
                ],
            )
        full = client.get(path + "?compact=true").json()["events"]
        compact = client.get(path + "?compact=true&defer_patch_inputs=true").json()[
            "events"
        ]
        assert [e.get("detail_deferred", False) for e in compact] == [
            False,
            True,
            True,
            False,
            False,
            False,
        ]
        assert json.loads(compact[1]["detail"]) == {"repository": "example/one"}
        assert compact[2]["detail"] is None
        assert compact[3:] == full[3:]
        for event in full[1:3]:
            assert client.get(path + f"/events/{event['id']}").json() == event
        assert (
            client.get(path + "/activity?defer_patch_inputs=true").json()["events"]
            == compact
        )


def test_windowed_messages_can_be_read_in_scoped_batches(tmp_path: Path) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        path, foreign = ["/api/sessions/" + _session(client, env) for _ in range(2)]
        older, recent = [
            client.post(path + "/messages", json={"prompt": task}).json()["run"]["id"]
            for task in ["First", "Second"]
        ]
        large = "A measured paragraph.\n" * 120
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.executemany(
                "INSERT INTO run_events(run_id, kind, text) VALUES (?, ?, ?)",
                [
                    (older, "text", large),
                    (older, "completed", large + "done"),
                    (recent, "completed", large),
                    (older, "text", "A short update"),
                    (older, "failed", large),
                ],
            )
        full = client.get(path + "?compact=true").json()["events"]
        events = client.get(path + "?compact=true&message_window=1").json()["events"]
        assert [e["id"] for e in events] == [e["id"] for e in full]
        assert [e for e in events if e.get("text_deferred")] == [
            {**e, "text": "", "text_deferred": True} for e in full[-5:-3]
        ]
        assert events[-3:] == full[-3:]
        params = [("ids", e["id"]) for e in full[-5:-3]]
        assert client.get(path + "/message-bodies", params=params).json() == {
            str(e["id"]): e["text"] for e in full[-5:-3]
        }
        assert client.get(foreign + "/message-bodies", params=params).status_code == 404
        assert (
            client.get(
                path + "/message-bodies", params={"ids": full[-1]["id"]}
            ).status_code
            == 404
        )
        assert (
            client.get(path + "/message-bodies", params=params * 17).status_code == 422
        )
        assert (
            client.get(path + "?compact=true&message_window=2").json()["events"] == full
        )


def test_run_refresh_returns_only_changed_runs_in_insertion_order(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        sid = _session(client, env)
        path = "/api/sessions/" + sid
        foreign = "/api/sessions/" + _session(client, env)

        def send(target: str, message: str) -> str:
            return client.post(target + "/messages", json={"prompt": message}).json()[
                "run"
            ]["id"]

        send(path, "Unchanged")
        active = send(path, "Existing task")
        start = client.get(path).json()["events"][-1]["id"]
        assert client.get(path + "/runs", params={"after": start}).json() == {
            "runs": [],
            "partial": True,
        }
        new = send(path, "New queued task")
        send(foreign, "Elsewhere")
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute("UPDATE runs SET status='running' WHERE id=?", (active,))
            db.execute(
                "INSERT INTO instructions(id,session_id,prompt,created_at) VALUES('follow',?,'Check another file','today')",
                (sid,),
            )
            db.execute(
                "INSERT INTO run_follow_ups(instruction_id,run_id,delivered) VALUES ('follow',?,0)",
                (active,),
            )
            db.execute(
                "UPDATE run_follow_ups SET delivered=1 WHERE instruction_id='follow'"
            )
        changed = client.get(path + "/runs", params={"after": start}).json()
        assert changed["partial"] and [r["id"] for r in changed["runs"]] == [
            active,
            new,
        ]
        assert changed["runs"][0]["follow_ups"] == [
            {"id": "follow", "prompt": "Check another file", "delivered": True}
        ]
        all_runs = client.get(path + "/runs").json()
        assert "partial" not in all_runs and len(all_runs["runs"]) == 3
        assert changed["runs"] == all_runs["runs"][1:]


def test_plain_watch_patch_counts_match_full_snapshot_and_stream(
    tmp_path: Path,
) -> None:
    import asyncio
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        sid = _session(client, _environment(client))
        path = "/api/sessions/" + sid
        rid = client.post(path + "/messages", json={"prompt": "Compare"}).json()["run"][
            "id"
        ]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.executemany(
                "INSERT INTO run_events(run_id,kind,text,detail) VALUES (?,?,?,?)",
                [
                    (rid, "diff", "one\r\ntwo\nthree\u2028four", None),
                    (rid, "run_diff", "", None),
                    (rid, "run_diff", "", "workspace"),
                    (rid, "text", "The answer", None),
                ],
            )
        full = client.get(path + "/run-history").json()["events"]
        summary = client.get(path + "/run-history?summarize_patches=true").json()[
            "events"
        ]
        assert summary == [
            full[0],
            {**full[1], "text": "", "diff_lines": 4},
            {**full[2], "diff_lines": 0},
            *full[3:],
        ]
        streamed = asyncio.run(
            container.list_session_events.execute(
                sid, 0, run_id=rid, summarize_patches=True
            )
        )
        assert [e.model_dump() for e in streamed.events] == summary


def test_stores_counts_for_new_patches_and_keeps_raw_and_deferred_views(
    tmp_path: Path,
) -> None:
    import asyncio
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        sid = _session(client, _environment(client))
        path = "/api/sessions/" + sid
        rid = client.post(path + "/messages", json={"prompt": "Compare"}).json()["run"][
            "id"
        ]
        patch = "one\r\ntwo\x85three\u2028"
        for observation in (
            WorkspaceDiff("example/one", patch),
            RunDiff("example/one", ""),
            RunDiff("example/two", None),
        ):
            asyncio.run(container.observe_run.execute(RunId(rid), observation))
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            assert db.execute(
                "SELECT patch_lines FROM run_events WHERE kind IN ('diff','run_diff') ORDER BY id"
            ).fetchall() == [(3,), (0,), (None,)]

        raw = client.get(path + "/run-history", params={"run_id": rid}).json()[
            "events"
        ][1:]
        assert [entry["text"] for entry in raw] == [patch, "", ""]
        assert all("diff_lines" not in entry for entry in raw)
        assert client.get(path + "/patches/" + str(raw[0]["id"])).json() == patch
        summarized = client.get(
            path + "/run-history", params={"run_id": rid, "summarize_patches": True}
        ).json()["events"][1:]
        assert summarized == [
            {**raw[0], "text": "", "diff_lines": 3},
            {**raw[1], "diff_lines": 0},
            raw[2],
        ]
        deferred = asyncio.run(
            container.list_session_events.execute(
                sid, 0, run_id=rid, defer_patches=True, summarize_patches=True
            )
        )
        assert [(event.detail, event.diff_lines) for event in deferred.events[1:]] == [
            ("deferred", None),
            ("deferred", None),
            ("workspace", None),
        ]


def test_old_tool_history_preserves_cursors_and_pages_per_completed_run(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        path, other = ["/api/sessions/" + _session(client, env) for _ in range(2)]
        old, failed, latest = [
            client.post(path + "/messages", json={"prompt": task}).json()["run"]["id"]
            for task in ("Old", "Failure", "Current")
        ]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute(
                "UPDATE runs SET status='completed',outcome_text='Done' WHERE id=?",
                (old,),
            )
            db.execute(
                "UPDATE runs SET status='failed',outcome_text='Failed' WHERE id=?",
                (failed,),
            )
            db.executemany(
                "INSERT INTO run_events(run_id,kind,text) VALUES(?, 'tool_call', 'shell')",
                [(old,)] * 102,
            )
            db.execute(
                "INSERT INTO run_events(run_id,kind,text) VALUES(?, 'text','Conversation note')",
                (old,),
            )
            db.executemany(
                "INSERT INTO run_events(run_id,kind,text) VALUES(?, 'tool_result', 'shell')",
                [(failed,), (latest,), (old,)],
            )
        full = client.get(path + "?compact=true&message_window=1").json()["events"]
        compact = client.get(
            path + "?compact=true&message_window=1&defer_old_tools=true"
        ).json()["events"]
        tools = [
            e for e in full if e["run_id"] == old and e["kind"].startswith("tool_")
        ]
        assert len(tools) == 103
        marker = compact[-1]
        assert (
            marker["kind"] == "tool_history"
            and marker["text"] == "103"
            and marker["id"] == full[-1]["id"]
        )
        endpoint = path + f"/runs/{old}/tools"
        through = {"through": marker["id"]}
        first = client.get(endpoint, params=through).json()["events"]
        second = client.get(
            endpoint, params={**through, "cursor": first[-1]["id"]}
        ).json()["events"]
        assert len(first) == 100 and first + second == tools
        assert (
            client.get(other + f"/runs/{old}/tools", params=through).json()["events"]
            == []
        )
        assert (
            client.get(endpoint, params={"through": first[1]["id"]}).json()["events"]
            == first[:2]
        )
        assert compact[:-1] == [e for e in full if e not in tools]


def test_run_index_projects_only_normalized_prompts_and_keeps_full_history(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/sessions/" + _session(client, _environment(client))
        prompt = "x" * 119 + " \u2003" * 4000 + "\n\t" + "section\u00a0" * 90
        run = client.post(path + "/messages", json={"prompt": prompt}).json()["run"]
        sid = path.rsplit("/", 1)[-1]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute(
                "INSERT INTO instructions VALUES ('extra', ?, ?, 'today')",
                (sid, "Large follow-up " * 2000),
            )
            db.execute(
                "INSERT INTO run_follow_ups(instruction_id,run_id,delivered) VALUES ('extra',?,1)",
                (run["id"],),
            )
        full = client.get(path).json()
        assert (
            full["runs"][0]["prompt"] == prompt.strip()
            and full["runs"][0]["follow_ups"]
        )
        assert full["events"]
        index = client.get(path + "?run_previews=true").json()
        assert index["events"] == []
        assert index["runs"] == [
            {**run, "prompt": " ".join(prompt.split())[:160], "follow_ups": []}
        ]
        assert client.get(path + "?include_events=false").json()["runs"] == full["runs"]


def test_message_character_pages_bound_search_data_and_scope_it_to_the_session(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        path, other = ["/api/sessions/" + _session(client, env) for _ in range(2)]
        run = client.post(path + "/messages", json={"prompt": "Review"}).json()["run"][
            "id"
        ]
        texts = [
            "**\u79fb\u884c** [plan](url)" * 200,
            "&#109;",
            "cat && ls",
            "&#x99c5;",
            "&Aacute;",
            "&#" + "9" * 5000 + ";",
            "![](x)",
            "\u212a",
            "".join(chr(0x4E00 + i) for i in range(257)),
        ]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            ids = [
                db.execute(
                    "INSERT INTO run_events(run_id,kind,text) VALUES (?,'text',?)",
                    (run, text),
                ).lastrowid
                for text in texts
            ]
        response = client.get(
            path + "/message-characters", params=[("ids", str(i)) for i in ids]
        )
        assert response.is_success and len(response.content) < 200
        expected = [
            "alnpru\u79fb\u884c",
            "019m",
            "aclst",
            "59cx\u99c5",
            "acetu\u00e1",
            "9",
            "aegimx",
            "k",
            None,
        ]
        assert response.json() == {
            str(i): v for i, v in zip(ids, expected, strict=True)
        }
        assert (
            client.get(
                other + "/message-characters", params={"ids": str(ids[0])}
            ).status_code
            == 404
        )
        assert (
            client.get(path + "/message-characters", params={"ids": 0}).status_code
            == 422
        )
        assert (
            client.get(
                path + "/message-characters", params={"ids": [1] * 257}
            ).status_code
            == 422
        )


def test_bucketed_search_keeps_every_character_and_supports_older_clients(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/sessions/" + _session(client, _environment(client))
        alphabet = "".join(chr(0x4E00 + i) for i in range(320))
        prompt = alphabet + "&#x99c5;"
        run = client.post(path + "/messages", json={"prompt": prompt}).json()["run"][
            "id"
        ]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            instruction_id = db.execute(
                "SELECT initial_instruction_id FROM runs WHERE id=?", (run,)
            ).fetchone()[0]
            event = db.execute(
                "INSERT INTO run_events(run_id,kind,text) VALUES (?,'text',?)",
                (run, prompt),
            ).lastrowid
            saturated = db.execute(
                "INSERT INTO run_events(run_id,kind,text) VALUES (?,'text',?)",
                (run, "".join(chr(0x4E00 + i) for i in range(960))),
            ).lastrowid
        endpoint = path + "/message-characters"
        assert client.get(endpoint, params={"ids": event}).json()[str(event)] is None
        body = {"ids": [instruction_id], "characters_only": True}
        assert (
            client.post(path + "/instruction-text", json=body).json()[instruction_id]
            is None
        )
        result = client.get(
            endpoint, params={"bucketed": True, "ids": [event, saturated]}
        ).json()
        assert result[str(saturated)] is None
        encoded = result[str(event)]
        assert encoded.startswith("~") and len(encoded) <= 256
        assert client.post(
            path + "/instruction-text", json={**body, "bucketed": True}
        ).json() == {instruction_id: encoded}
        mask = int(encoded[1:], 16)
        assert all(mask & (1 << (ord(c) % 960)) for c in alphabet + "59cx\u99c5")
        assert mask.bit_count() < 960
        assert client.post(
            path + "/instruction-text", json={"ids": [instruction_id], "bucketed": True}
        ).json() == {instruction_id: prompt}


def test_run_history_pages_keep_the_original_snapshot_boundary(tmp_path: Path) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        path = "/api/sessions/" + _session(client, env)
        other = "/api/sessions/" + _session(client, env)
        run = client.post(path + "/messages", json={"prompt": "test " * 1000}).json()[
            "run"
        ]["id"]

        def append(count: int) -> None:
            with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
                db.executemany(
                    "INSERT INTO run_events(run_id,kind,text) VALUES(?,'diff',?)",
                    [(run, "+one\n+two\n")] * count,
                )

        append(214)
        full = client.get(
            path + "/run-history", params={"summarize_patches": True}
        ).json()
        head = client.get(
            path + "/run-history", params={"page_size": 8, "summarize_patches": True}
        ).json()
        through = head["history_through"]
        assert through == full["events"][-1]["id"]
        assert len(head["runs"][0]["prompt"]) == 160 and "history_through" not in full
        assert (
            "history_through"
            not in client.get(
                path + "/run-history", params={"page_size": 8, "cursor": through}
            ).json()
        )
        assert len(head["events"]) == 8
        append(1)
        import json

        params = {
            "cursor": head["events"][-1]["id"],
            "through": through,
            "run_id": run,
            "summarize_patches": True,
        }
        stream = client.get(path + "/events", params=params).text.split("\n\n")
        assert stream[-2] == f"event: replay_end\ndata: {through}"
        tail = [
            json.loads(frame.split("data: ", 1)[1])
            for frame in stream
            if "event: activity" in frame
        ]
        assert head["events"] + tail == full["events"]
        assert (
            client.get(other + "/events", params=params).text
            == f"event: replay_end\ndata: {through}\n\n"
        )
        assert (
            client.get(path + "/run-history", params={"cursor": through}).json()[
                "events"
            ][0]["id"]
            > through
        )


def test_archived_instructions_keep_full_text_for_reads_and_recovery(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        path, foreign = ["/api/sessions/" + _session(client, env) for _ in range(2)]
        prompt = "abcde " * 210 + "original ending"
        follow = "Check this " * 150 + "follow-up ending"
        old, failed, recent = [
            client.post(path + "/messages", json={"prompt": prompt}).json()["run"]["id"]
            for _ in range(3)
        ]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute(
                "UPDATE runs SET status='completed',outcome_text='done' WHERE id IN (?,?)",
                (old, recent),
            )
            db.execute(
                "UPDATE runs SET status='failed',outcome_text='failed' WHERE id=?",
                (failed,),
            )
            db.execute(
                "INSERT INTO instructions VALUES ('follow',?,?, 'today')",
                (path.rsplit("/", 1)[-1], follow),
            )
            db.execute(
                "INSERT INTO run_follow_ups(instruction_id,run_id,delivered) VALUES ('follow',?,1)",
                (old,),
            )
        plain = client.get(path).json()
        flags = {"compact": True, "message_window": 1}
        assert client.get(path, params=flags).json()["runs"] == plain["runs"]
        indexed = client.get(
            path, params={**flags, "defer_old_instructions": True}
        ).json()["runs"]
        first = indexed[0]
        assert first["prompt"] == prompt[:160] and first["prompt_ref"]
        item = first["follow_ups"][0]
        assert item == {
            "id": "follow",
            "delivered": True,
            "prompt": follow[:160],
            "prompt_ref": "follow",
        }
        assert indexed[1:] == plain["runs"][1:]
        endpoint = path + "/instruction-text"
        request = {"ids": [first["prompt_ref"], "follow"]}
        assert client.post(endpoint, json=request).json() == {
            first["prompt_ref"]: prompt,
            "follow": follow,
        }
        chars = client.post(endpoint, json={**request, "characters_only": True}).json()
        assert "g" in chars[first["prompt_ref"]] and len(chars["follow"]) < 32
        assert (
            client.post(foreign + "/instruction-text", json=request).status_code == 404
        )
        assert client.post(endpoint, json={"ids": ["follow"] * 33}).status_code == 422
        assert client.post(endpoint, json={"ids": []}).status_code == 422


def test_reads_one_runs_instructions_across_a_terminal_transition(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = _test_container(Settings(tmp_path), agent=_Agent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = _environment(client)
        path, other = ["/api/sessions/" + _session(client, env) for _ in range(2)]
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


def test_repository_policy_snapshot_validation_and_restart(tmp_path: Path) -> None:
    def client() -> TestClient:
        app = create_app(
            _test_container(Settings(tmp_path), agent=_Agent()), start_worker=False
        )
        return TestClient(app, base_url="http://localhost")

    inherited = '# keep this comment\n[repositories."example/one"]\npush.session_branch="allow"\n'
    override = '[repositories."example/one"]\ncreate_pull_request="deny"\n'
    config = {
        "name": "Development",
        "image": "python:3.11",
        "repositories": ["example/one"],
    }
    with client() as api:
        response = api.post(
            "/api/environments", json={**config, "repository_policy": inherited}
        )
        assert response.status_code == 201
        env_id = response.json()["environment"]["id"]
        session_id = _session(api, env_id)
        path = f"/api/sessions/{session_id}/repository-policy"
        assert api.get(path).json() == {"environment": inherited, "session": ""}
        assert (
            api.put(f"/api/environments/{env_id}", json=config).json()["environment"][
                "repository_policy"
            ]
            == inherited
        )
        assert api.put(
            f"/api/environments/{env_id}", json={**config, "repository_policy": ""}
        ).is_success
        assert api.put(path, json={"session": override}).json() == {
            "environment": inherited,
            "session": override,
        }
        for invalid in (
            "[",
            '[repositories."other/repo"]',
            "unknown=1",
            '[repositories."example/one"]\npush.other_branches="maybe"',
        ):
            assert api.put(path, json={"session": invalid}).status_code == 422
            assert (
                api.put(
                    f"/api/environments/{env_id}",
                    json={**config, "repository_policy": invalid},
                ).status_code
                == 422
            )
        new_session = _session(api, env_id)
        assert api.get(f"/api/sessions/{new_session}/repository-policy").json() == {
            "environment": "",
            "session": "",
        }
    with client() as api:
        assert api.get(path).json() == {"environment": inherited, "session": override}

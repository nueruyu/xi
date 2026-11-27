from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from xi_api._composition import AppContainer, Settings
from xi_api.main import create_app
from xi_core.application.sessions import (
    CodingAgent,
    FollowUpInbox,
    RecordEvent,
    RunEvent,
    SessionWorkspaces,
)
from xi_core.domain.session import Run, RunId, Session, SessionId


class _Agent(CodingAgent):
    def __init__(self) -> None:
        self.runs: list[tuple[Session, Run]] = []
        self.deleted: list[str] = []

    async def run(
        self,
        session: Session,
        run: Run,
        previous_run_ids: list[RunId],
        record: RecordEvent,
        follow_ups: FollowUpInbox | None = None,
    ) -> str:
        self.runs.append((session, run))
        await record(RunEvent(run.id, "tool_call", "shell", "git status"))
        await record(RunEvent(run.id, "diff", "+test", repository="example/one"))
        if run.publication == "pull_request":
            await record(
                RunEvent(
                    run.id,
                    "pull_request",
                    "https://github.com/example/one/pull/1",
                    repository="example/one",
                )
            )
        return f"Completed with {len(previous_run_ids)} previous runs."

    async def delete_history(self, conversation_id: SessionId) -> None:
        self.deleted.append(conversation_id.value)


class _Workspaces(SessionWorkspaces):
    def __init__(self) -> None:
        self.deleted: list[str] = []

    async def delete(self, session: Session) -> None:
        self.deleted.append(session.id.value)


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
    container = AppContainer(
        Settings(tmp_path), agent=_Agent(), workspaces=_Workspaces()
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


def _wait_completed(client: TestClient, session: str) -> None:
    deadline = monotonic() + 5
    while monotonic() < deadline:
        response = client.get(f"/api/sessions/{session}")
        assert response.status_code == 200
        if response.json()["runs"][-1]["status"] == "completed":
            return
        sleep(0.05)
    raise AssertionError("The worker did not complete the run.")


def test_session_owns_workspace_history_and_publication(tmp_path: Path) -> None:
    agent, workspaces = _Agent(), _Workspaces()
    container = AppContainer(Settings(tmp_path), agent=agent, workspaces=workspaces)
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

        for prompt, authority in [
            ("Implement the change without a PR", "none"),
            ("PR \u307e\u3067\u4f5c\u3063\u3066", "pull_request"),
        ]:
            response = client.post(
                f"/api/sessions/{session}/messages", json={"prompt": prompt}
            )
            assert response.status_code == 202
            assert response.json()["run"]["publication"] == authority
            _wait_completed(client, session)
        assert [r.publication for _, r in agent.runs] == [
            "none",
            "pull_request",
        ]
        assert len(agent.runs[1][0].environment.repositories) == 2

    restarted = AppContainer(Settings(tmp_path), agent=agent, workspaces=workspaces)
    with TestClient(create_app(restarted), base_url="http://localhost") as client:
        detail = client.get(f"/api/sessions/{session}").json()
        assert [r["status"] for r in detail["runs"]] == ["completed", "completed"]
        assert any(event["kind"] == "pull_request" for event in detail["events"])
        assert detail["events"][-1]["text"] == "Completed with 1 previous runs."
        assert client.delete(f"/api/sessions/{session}").status_code == 204
        assert client.get(f"/api/sessions/{session}").status_code == 404
        assert agent.deleted == [session]
        assert workspaces.deleted == [session]


def test_cross_origin_writes_are_rejected_and_follow_ups_are_queued(
    tmp_path: Path,
) -> None:
    container = AppContainer(
        Settings(tmp_path), agent=_Agent(), workspaces=_Workspaces()
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        session = _session(client, _environment(client))
        url = f"/api/sessions/{session}/messages"
        payload = {"prompt": "Please open a PR", "publication": "pull_request"}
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
    from xi_core.application import environments, sessions

    container = AppContainer(
        Settings(tmp_path), agent=_Agent(), workspaces=_Workspaces()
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
                    environments.SaveEnvironmentRequest(
                        name="Code", repositories=["example/one"]
                    )
                )
                session = await container.create_session.execute(
                    sessions.CreateSessionRequest(environment_id=env.environment.id)
                )
                identifier = session.session.id
                run = await container.send_message.execute(
                    identifier, sessions.SendMessageRequest(prompt="Inspect the repo.")
                )
                queue = await container.list_session_events.execute(identifier, 0)
                cursor = queue.events[0].id
                async with container.database.transaction_scope():
                    await container.run_activity_log.append(
                        RunEvent(RunId(run.run.id), "tool_call", "shell")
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
                        assert '"kind":"tool_call"' in await anext(lines)
        finally:
            server.should_exit = True
            await task


async def test_follow_up_waits_for_the_current_run_and_keeps_its_own_grant(
    tmp_path: Path,
) -> None:
    import asyncio

    from xi_core.application import environments, sessions

    started = asyncio.Event()
    release = asyncio.Event()

    class BlockingAgent(_Agent):
        async def run(
            self,
            session: Session,
            run: Run,
            previous_run_ids: list[RunId],
            record: RecordEvent,
            follow_ups: FollowUpInbox | None = None,
        ) -> str:
            if not self.runs:
                started.set()
                await release.wait()
            return await super().run(session, run, previous_run_ids, record, follow_ups)

    agent = BlockingAgent()
    container = AppContainer(Settings(tmp_path), agent=agent, workspaces=_Workspaces())
    await container.database.initialize()
    environment = await container.save_environment.execute(
        environments.SaveEnvironmentRequest(
            name="Development", repositories=["example/one"]
        )
    )
    session = await container.create_session.execute(
        sessions.CreateSessionRequest(environment_id=environment.environment.id)
    )
    session_id = session.session.id
    first = await container.send_message.execute(
        session_id, sessions.SendMessageRequest(prompt="Inspect the worktree")
    )

    class FailedActivityLog(sessions.RunActivityLog):
        async def append(self, event: RunEvent) -> None:
            raise RuntimeError("Test activity write failure")

    execution = sessions.ExecuteNextRun(
        container.session_repository,
        container.run_repository,
        FailedActivityLog(),
        agent,
        container.active_runs,
        container.transaction_scope,
    )
    with pytest.raises(RuntimeError, match="activity write failure"):
        await execution.execute()
    idle = await container.session_repository.get(SessionId(session_id))
    assert idle is not None and idle.active_run_id is None
    queued = await container.run_repository.get(RunId(first.run.id))
    assert queued is not None and queued.status == "queued"

    executing = asyncio.create_task(container.execute_next_run.execute())
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        second = await container.send_message.execute(
            session_id,
            sessions.SendMessageRequest(
                prompt="Open a pull request", publication="pull_request"
            ),
        )
        detail = await container.get_session.execute(session_id)
        assert [run.id for run in detail.runs] == [first.run.id, second.run.id]
        assert [run.status for run in detail.runs] == ["running", "queued"]
        reserved = await container.session_repository.get(SessionId(session_id))
        assert reserved is not None
        assert reserved.active_run_id == RunId(first.run.id)
        assert not await container.execute_next_run.execute()
    finally:
        release.set()
        await executing

    assert await container.execute_next_run.execute()
    instructions = [run.initial_instruction for _, run in agent.runs]
    assert [item.prompt for item in instructions] == [
        "Inspect the worktree",
        "Open a pull request",
    ]
    assert [run.publication for _, run in agent.runs] == ["none", "pull_request"]
    assert (
        len({item.id.value for item in instructions} | {first.run.id, second.run.id})
        == 4
    )
    detail = await container.get_session.execute(session_id)
    assert all(run.status == "completed" for run in detail.runs)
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
    container = AppContainer(
        Settings(tmp_path), agent=_Agent(), workspaces=_Workspaces()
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
        async def run(
            self,
            session: Session,
            run: Run,
            previous_run_ids: list[RunId],
            record: RecordEvent,
            follow_ups: FollowUpInbox | None = None,
        ) -> str:
            if run.initial_instruction.prompt == "Start long work":
                started.set()
                try:
                    assert await asyncio.to_thread(deliver.wait, 5)
                    assert follow_ups is not None
                    pending = await follow_ups.pending()
                    assert [item.prompt for item in pending] == ["Keep the public API"]
                    assert not run.can_push
                    await follow_ups.delivered(pending[0].id)
                    await follow_ups.delivered(pending[0].id)
                    assert not await follow_ups.pending()
                    delivered.set()
                    await asyncio.Event().wait()
                finally:
                    cleaning.set()
                    assert await asyncio.to_thread(release.wait, 5)
                    await record(
                        RunEvent(run.id, "diff", "+saved", repository="example/one")
                    )
            return await super().run(session, run, previous_run_ids, record, follow_ups)

    agent, workspaces = StoppableAgent(), _Workspaces()
    container = AppContainer(Settings(tmp_path), agent=agent, workspaces=workspaces)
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
            accepted = {
                item["text"]: item["detail"]
                for item in detail["events"]
                if item["kind"] == "follow_up_accepted"
            }
            assert set(accepted) == {"Keep the public API", "Not delivered"}
            assert [
                item["detail"]
                for item in detail["events"]
                if item["kind"] == "follow_up_delivered"
            ] == [accepted["Keep the public API"]]
            kinds = [
                item["kind"] for item in detail["events"] if item["run_id"] == run["id"]
            ]
            assert kinds[-3:] == ["stopping", "diff", "stopped"]
            assert not workspaces.deleted
            assert [executed.id.value for _, executed in agent.runs] == [queued["id"]]
            assert client.post(f"{run_path}/stop").status_code == 202
        finally:
            release.set()
            deliver.set()

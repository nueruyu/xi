from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from xi.composition import AppContainer, Settings
from xi.domain.session import SessionId
from xi.presentation.api.main import create_app

from .support import (
    DeletionLog,
    RecordingAgent,
    create_environment,
    create_session,
    make_container,
    wait_completed,
)


@pytest.mark.parametrize(
    "title", [{}, {"title": None}, {"title": ""}, {"title": "   "}]
)
def test_create_session_defaults_blank_or_omitted_title(
    tmp_path: Path, title: dict[str, str | None]
) -> None:
    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        delete_workspace=DeletionLog().delete,
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        response = client.post(
            "/api/sessions",
            json={"environment_id": create_environment(client), **title},
        )
        assert response.status_code == 201, response.text
        session = response.json()["session"]
        assert session["title"] is None
        assert (
            client.get(f"/api/sessions/{session['id']}").json()["session"]["title"]
            is None
        )


def test_session_rename_keeps_queued_work_and_survives_restart(tmp_path: Path) -> None:
    def app():
        return create_app(
            make_container(
                Settings(tmp_path),
                agent=RecordingAgent(),
                delete_workspace=DeletionLog().delete,
            ),
            start_worker=False,
        )

    with TestClient(app(), base_url="http://localhost") as client:
        sid = create_session(client, create_environment(client))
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


def test_session_list_is_ordered_by_latest_activity(tmp_path: Path) -> None:
    def app():
        return create_app(
            make_container(Settings(tmp_path), agent=RecordingAgent()),
            start_worker=False,
        )

    with TestClient(app(), base_url="http://localhost") as client:
        environment = create_environment(client)
        older = create_session(client, environment)
        newer = create_session(client, environment)

        def session_ids() -> list[str]:
            return [
                item["id"] for item in client.get("/api/sessions").json()["sessions"]
            ]

        assert session_ids() == [newer, older]
        assert (
            client.post(
                f"/api/sessions/{older}/messages", json={"prompt": "Resume work"}
            ).status_code
            == 202
        )
        assert session_ids() == [older, newer]
        assert client.get(f"/api/sessions/{newer}").status_code == 200
        assert session_ids() == [older, newer]
        assert (
            client.patch(
                f"/api/sessions/{newer}", json={"title": "Renamed"}
            ).status_code
            == 200
        )
        assert session_ids() == [newer, older]

    with TestClient(app(), base_url="http://localhost") as client:
        assert [
            item["id"] for item in client.get("/api/sessions").json()["sessions"]
        ] == [newer, older]


def test_session_preserves_runs_and_owns_workspace_and_history(tmp_path: Path) -> None:
    agent, workspaces = RecordingAgent(), DeletionLog()
    container = make_container(
        Settings(tmp_path),
        agent=agent,
        delete_workspace=workspaces.delete,
    )
    with TestClient(create_app(container), base_url="http://localhost") as client:
        environment = create_environment(client)
        session = create_session(client, environment)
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
            wait_completed(client, session)
        assert client.get(f"/api/sessions/{session}/publication-approvals").json() == {
            "pending": [],
            "grants": [],
            "managed_targets": [
                {
                    "repository": repository,
                    "branch": f"xi/session-{session}",
                    "number": None,
                }
                for repository in ("example/one", "example/two")
            ],
        }
        assert agent.runs[1].repositories == ("example/one", "example/two")

    restarted = make_container(
        Settings(tmp_path),
        agent=agent,
        delete_workspace=workspaces.delete,
    )
    with TestClient(create_app(restarted), base_url="http://localhost") as client:
        detail = client.get(f"/api/sessions/{session}").json()
        assert [r["status"] for r in detail["runs"]] == ["completed", "completed"]
        assert detail["events"][-2]["text"] == "Completed with 1 previous runs."
        assert detail["events"][-1]["kind"] == "completed"
        assert detail["events"][-1]["text"] == ""
        assert client.delete(f"/api/sessions/{session}").status_code == 204
        assert client.get(f"/api/sessions/{session}").status_code == 404
        assert workspaces.deleted == [session]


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
                name TEXT, image TEXT, repositories TEXT, title TEXT NOT NULL, created_at TEXT, deleting INTEGER);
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
    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        delete_workspace=DeletionLog().delete,
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        previous = client.get("/api/sessions/session").json()
        assert previous["session"]["title"] == "Work"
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


def test_legacy_run_grant_is_removed_without_losing_the_instruction(
    tmp_path: Path, legacy_database: Path
) -> None:
    from contextlib import closing
    from sqlite3 import connect

    path = "/api/sessions/session"
    run_id = "run"
    with closing(connect(legacy_database)) as database:
        database.executescript("""
            INSERT INTO instructions VALUES ('initial','session','Old request','2026-01-01T00:00:00Z');
            INSERT INTO runs(id,session_id,initial_instruction_id,status,created_at)
                VALUES ('run','session','initial','queued','2026-01-01T00:00:00Z');
            ALTER TABLE instructions ADD COLUMN publication TEXT NOT NULL DEFAULT 'pull_request';
        """)

    restarted = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(restarted, start_worker=False), base_url="http://localhost"
    ) as client:
        [queued] = client.get(path).json()["runs"]
        assert queued["id"] == run_id and queued["prompt"] == "Old request"
        assert queued["status"] == "queued" and "publication" not in queued
        assert client.get(f"{path}/publication-approvals").json() == {
            "pending": [],
            "grants": [],
            "managed_targets": [
                {
                    "repository": repository,
                    "branch": "xi/session-session",
                    "number": None,
                }
                for repository in ("example/one", "example/two")
            ],
        }
        assert (
            client.post(f"{path}/messages", json={"prompt": "New request"}).status_code
            == 202
        )

    with closing(connect(tmp_path / "xi.sqlite3")) as database:
        assert "publication" not in [
            row[1] for row in database.execute("PRAGMA table_info(instructions)")
        ]


async def test_session_uses_saved_network_hosts_at_creation(tmp_path: Path) -> None:
    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        inherited_session = create_session(client, env)
        fields = {"name": "Python tools", "repositories": ["example/one"]}
        path = f"/api/environments/{env}"
        repository_policy = (
            '# keep this comment\n[repositories."example/one"]\nread="deny"\n'
        )
        created = client.put(
            path,
            json={**fields, "repository_policy": repository_policy, "https_hosts": []},
        )
        assert created.is_success, created.text
        assert created.json()["environment"]["repository_policy"] == repository_policy
        combined = created.json()["environment"]["environment_policy"]
        assert (
            client.put(
                path, json={**fields, "environment_policy": combined, "https_hosts": []}
            ).status_code
            == 422
        )
        invalid = client.put(
            path,
            json={**fields, "https_hosts": ["*.example.org"]},
        )
        assert invalid.status_code == 422
        response = client.put(
            path,
            json={**fields, "https_hosts": ["PyPI.org", "files.pythonhosted.org"]},
        )
        assert response.is_success, response.text
        saved = response.json()["environment"]
        assert saved["repository_policy"] == repository_policy
        assert saved["https_hosts"] == [
            "pypi.org",
            "files.pythonhosted.org",
        ]
        online = create_session(client, env)
    first = await container.session_repository.get(SessionId(inherited_session))
    second = await container.session_repository.get(SessionId(online))
    assert first and "registry.npmjs.org" in first.environment.https_hosts
    assert second and second.repository_decision("example/one", "read", "") == "deny"
    assert second and second.environment.https_hosts == (
        "pypi.org",
        "files.pythonhosted.org",
    )


def test_second_server_cannot_recover_another_servers_running_work(
    tmp_path: Path,
) -> None:
    settings = Settings(tmp_path)

    def app():
        return create_app(
            make_container(settings, agent=RecordingAgent()), start_worker=False
        )

    with TestClient(app(), base_url="http://localhost") as first:
        path = "/api/sessions/" + create_session(first, create_environment(first))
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
        run_path = f"{path}/runs/{run['id']}"
        assert first.get(run_path).json()["status"] == "running"
    with TestClient(app(), base_url="http://localhost") as replacement:
        assert replacement.get(run_path).json()["status"] == "interrupted"


def test_repository_policy_snapshot_validation_and_restart(tmp_path: Path) -> None:
    def client() -> TestClient:
        app = create_app(
            make_container(Settings(tmp_path), agent=RecordingAgent()),
            start_worker=False,
        )
        return TestClient(app, base_url="http://localhost")

    inherited = (
        '# keep this comment\n[repositories."example/one"]\npush.managed="allow"\n'
    )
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
        session_id = create_session(api, env_id)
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
        invalid = '[repositories."other/repo"]'
        assert api.put(path, json={"session": invalid}).status_code == 422
        assert (
            api.put(
                f"/api/environments/{env_id}",
                json={**config, "repository_policy": invalid},
            ).status_code
            == 422
        )
        new_session = create_session(api, env_id)
        assert api.get(f"/api/sessions/{new_session}/repository-policy").json() == {
            "environment": "",
            "session": "",
        }
    with client() as api:
        assert api.get(path).json() == {"environment": inherited, "session": override}


async def test_migrates_environment_and_session_host_lists_independently(
    tmp_path: Path, legacy_database: Path
) -> None:
    import sqlite3

    settings = Settings(tmp_path)
    env_id, session_id = "env", "session"
    # Restore the on-disk representation of a pre-policy environment and its earlier snapshot.
    with sqlite3.connect(legacy_database) as db:
        for table in ("environments", "sessions"):
            db.execute(
                f"ALTER TABLE {table} ADD COLUMN https_hosts TEXT NOT NULL DEFAULT '[]'"
            )
        db.execute(
            "UPDATE environments SET https_hosts = ?", ('["internal.example.org"]',)
        )
        db.execute(
            "UPDATE sessions SET environment_policy = ?",
            ('[repositories."example/one"]\nread="deny"',),
        )

    for _ in range(2):
        container = make_container(settings, agent=RecordingAgent())
        with TestClient(
            create_app(container, start_worker=False), base_url="http://localhost"
        ) as api:
            saved = api.get("/api/environments").json()["environments"][0]
            assert saved["https_hosts"] == ["internal.example.org"]
            assert 'mode = "allowlist"' in saved["environment_policy"]
            assert saved["repository_policy"] == ""
            updated = api.put(
                f"/api/environments/{env_id}",
                json={
                    "name": saved["name"],
                    "repositories": saved["repositories"],
                    "https_hosts": ["internal.example.org"],
                },
            )
            assert updated.is_success, updated.text
            assert (
                'mode = "allowlist"'
                in updated.json()["environment"]["environment_policy"]
            )
            path = f"/api/sessions/{session_id}/environment-policy"
            assert "inherit = false" in api.get(path).json()["environment"]
            assert api.put(path, json={"session": ""}).is_success
            offline = await container.session_repository.get(SessionId(session_id))
            assert offline and offline.https_hosts == ()
            assert offline.web_research.mode == "disabled"
            assert offline.repository_decision("example/one", "read", "") == "deny"
            assert api.put(
                path,
                json={
                    "session": '[network.allowed_https_hosts]\nadd=["only.example.org"]'
                },
            ).is_success
            current = await container.session_repository.get(SessionId(session_id))
            assert current and current.https_hosts == ("only.example.org",)
            assert current.web_research.mode == "disabled"


def test_session_preview_uses_captured_defaults_after_restart(tmp_path: Path) -> None:
    import sqlite3

    def client() -> TestClient:
        return TestClient(
            create_app(
                make_container(Settings(tmp_path), agent=RecordingAgent()),
                start_worker=False,
            ),
            base_url="http://localhost",
        )

    with client() as api:
        environment = create_environment(api)
        session = create_session(api, environment)
    with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
        # A session from a release with different built-in registry hosts.
        db.execute(
            "UPDATE sessions SET default_https_hosts = ? WHERE id = ?",
            ('["old.example.org"]', session),
        )
    with client() as api:
        path = f"/api/sessions/{session}/environment-policy"
        assert api.get(path).json()["inherited_https_hosts"] == ["old.example.org"]
        response = api.put(
            path, json={"session": "[network.allowed_https_hosts]\nadd=[]"}
        )
        assert response.json()["inherited_https_hosts"] == ["old.example.org"]
        assert (
            "registry.npmjs.org"
            in api.get("/api/environments").json()["environments"][0]["https_hosts"]
        )


async def test_background_usage_does_not_change_session_recency(tmp_path: Path) -> None:
    from decimal import Decimal

    from xi.application.environment import SaveEnvironmentRequest
    from xi.application.run import (
        SESSION_SUMMARY_PURPOSE,
        AgentText,
        InferenceUsageRecord,
        ModelUsage,
        SendMessageRequest,
    )
    from xi.application.session import CreateSessionRequest
    from xi.domain.run import RunId

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    await container.database.initialize()
    env = await container.save_environment.execute(
        SaveEnvironmentRequest(name="Test", repositories=["example/repo"])
    )
    old = await container.create_session.execute(
        CreateSessionRequest(environment_id=env.environment.id)
    )
    run = await container.send_message.execute(
        old.session.id, SendMessageRequest(prompt="Old work")
    )
    new = await container.create_session.execute(
        CreateSessionRequest(environment_id=env.environment.id)
    )
    old_id = SessionId(old.session.id)
    before = await container.session_repository.get(old_id)
    assert before is not None
    run_id = RunId(run.run.id)
    await container.run_observations.record(
        run_id,
        InferenceUsageRecord(
            "summary",
            SESSION_SUMMARY_PURPOSE,
            ModelUsage(1, 10, 2, 0, 0, 0, Decimal("0.01")),
        ),
    )
    assert await container.session_repository.get(old_id) == before
    events = await container.list_session_events.execute(old.session.id, 0)
    assert events.events[-1].kind == "usage_updated"
    await container.run_observations.record(run_id, AgentText("New activity"))
    after = await container.session_repository.get(old_id)
    assert after is not None
    latest = await container.session_repository.get(SessionId(new.session.id))
    assert latest is not None
    assert after.updated_at > latest.updated_at

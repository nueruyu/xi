import json
from pathlib import Path

from fastapi.testclient import TestClient
from xi.application.run import (
    AgentText,
    CodingAgentRequest,
    CodingAgentResult,
    GenerationPreview,
    RunDiff,
    RunObservation,
    ToolCall,
    ToolFinished,
    ToolProgress,
    WorkspaceDiff,
)
from xi.composition import Settings
from xi.domain.run import OutputId, RunId
from xi.domain.session import SessionId
from xi.domain.tool_execution import ProcessOutput, ToolExecutionId
from xi.presentation.api.main import create_app

from .support import (
    DeletionLog,
    RecordingAgent,
    create_environment,
    create_session,
    make_container,
    wait_completed,
)


async def test_sse_resumes_after_saved_event(tmp_path: Path) -> None:
    import asyncio
    import socket

    import httpx
    import uvicorn
    from xi.application import environment as environment_app
    from xi.application import run as run_app
    from xi.application import session as session_app

    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        delete_workspace=DeletionLog().delete,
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
                preview_session = SessionId(identifier)
                run = await container.send_message.execute(
                    identifier, run_app.SendMessageRequest(prompt="Inspect the repo.")
                )
                async with container.transaction_scope():
                    current = await container.run_repository.get(RunId(run.run.id))
                    workspace = await container.session_repository.get(preview_session)
                    assert current is not None and workspace is not None
                    await container.run_repository.save(current.start())
                    await container.history_recorder.record(
                        current.id, "started", "Run started."
                    )
                    await container.session_repository.save(
                        workspace.reserve_workspace(current.id)
                    )
                reasoning = GenerationPreview(
                    run.run.id, "Reasoning text", kind="reasoning"
                )
                queue = await container.list_session_events.execute(identifier, 0)
                cursor = queue.events[-1].id
                async with container.database.transaction_scope():
                    await container.record_observation(
                        RunObservation(
                            RunId(run.run.id),
                            ToolCall(
                                "shell", "{}", "call-one", ToolExecutionId("exec-one")
                            ),
                        )
                    )

                async with httpx.AsyncClient(trust_env=False) as client:
                    async with client.stream(
                        "GET",
                        f"http://127.0.0.1:{port}/api/sessions/{identifier}/events?include_preview=true",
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
                        container.event_feed.publish(
                            SessionId("other"), GenerationPreview("other", "private")
                        )
                        container.event_feed.publish(preview_session, reasoning)
                        container.event_feed.publish(preview_session, None)
                        container.event_feed.publish(
                            preview_session,
                            GenerationPreview(
                                run.run.id, "part one", output_id="part-1"
                            ),
                        )
                        assert await anext(lines) == "event: generation_preview"
                        assert json.loads(
                            (await anext(lines)).removeprefix("data: ")
                        ) == {
                            "run_id": run.run.id,
                            "text": "part one",
                            "tool_name": None,
                            "kind": "text",
                            "output_id": "part-1",
                        }
                        assert await anext(lines) == ""
                        await container.run_observations.record(
                            RunId(run.run.id), AgentText("part one", OutputId("part-1"))
                        )
                        container.event_feed.publish(preview_session, None)
                        assert await anext(lines) == f"id: {cursor + 2}"
                        assert await anext(lines) == "event: activity"
                        assert '"output_id":"part-1"' in await anext(lines)
                        assert await anext(lines) == ""
                        assert await anext(lines) == "event: generation_preview"
                        assert await anext(lines) == "data: null"
                        assert await anext(lines) == ""
                        for tail in ("first line", "latest line"):
                            await container.run_observations.record(
                                RunId(run.run.id),
                                ToolProgress(
                                    "shell",
                                    "call-one",
                                    ProcessOutput(tail, "waiting"),
                                ),
                            )
                            remaining = await container.list_session_events.execute(
                                identifier, cursor + 2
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
                        await container.run_observations.record(
                            RunId(run.run.id),
                            ToolFinished(
                                "call-one",
                                "shell",
                                "completed",
                                "done",
                            ),
                        )
                        finished = await container.list_session_events.execute(
                            identifier, cursor
                        )
                        assert [
                            (event.kind, event.tool_state) for event in finished.events
                        ] == [
                            ("tool_call", "queued"),
                            ("text", None),
                            ("tool_result", "completed"),
                        ]
                        assert await anext(lines) == f"id: {finished.events[-1].id}"
                        assert await anext(lines) == "event: activity"
                        assert '"kind":"tool_result"' in await anext(lines)
                        assert await anext(lines) == ""
                        with container.event_feed.workspace_opening(
                            SessionId(identifier), RunId(run.run.id)
                        ):
                            assert await anext(lines) == "event: workspace_opening"
                            assert (
                                await anext(lines) == f"data: {json.dumps(run.run.id)}"
                            )
                            assert await anext(lines) == ""
                        assert await anext(lines) == "event: workspace_opening"
                        assert await anext(lines) == "data: null"
                        assert await anext(lines) == ""
                        assert (
                            await container.list_session_events.execute(
                                identifier, cursor
                            )
                        ).events == finished.events
                    container.event_feed.publish(preview_session, reasoning)
                    async with client.stream(
                        "GET",
                        f"http://127.0.0.1:{port}/api/sessions/{identifier}/events"
                        f"?cursor={finished.events[-1].id}&include_preview=true"
                        "&include_reasoning_preview=true",
                    ) as response:
                        assert response.status_code == 200
                        lines = response.aiter_lines()
                        assert await anext(lines) == "event: generation_preview"
                        assert json.loads(
                            (await anext(lines)).removeprefix("data: ")
                        ) == {
                            "run_id": run.run.id,
                            "text": "Reasoning text",
                            "tool_name": None,
                            "kind": "reasoning",
                            "output_id": None,
                        }
        finally:
            server.should_exit = True
            await task


def test_deferred_patch_bodies_are_scoped_to_the_session(tmp_path: Path) -> None:
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        sid, other = create_session(client, env), create_session(client, env)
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

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        path = "/api/sessions/" + create_session(client, env)
        other = "/api/sessions/" + create_session(client, env)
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
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        sid, other = create_session(client, env), create_session(client, env)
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


def test_compact_timeline_preserves_unique_messages_and_the_last_cursor(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/sessions/" + create_session(client, create_environment(client))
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
            db.execute(
                "INSERT INTO run_events(run_id, kind, text) VALUES (?, 'completed', 'Answer')",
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


def test_compact_timeline_preserves_output_identity(tmp_path: Path) -> None:
    class RepeatedTextAgent(RecordingAgent):
        async def run(self, request: CodingAgentRequest) -> CodingAgentResult:
            for identifier in (OutputId("first"), OutputId("last")):
                await container.run_observations.record(
                    request.run_id, AgentText("Same", identifier)
                )
            return CodingAgentResult("Same", (OutputId("last"),))

    container = make_container(Settings(tmp_path), agent=RepeatedTextAgent())
    with TestClient(create_app(container), base_url="http://localhost") as client:
        session = create_session(client, create_environment(client))
        path = f"/api/sessions/{session}"
        assert (
            client.post(path + "/messages", json={"prompt": "Answer"}).status_code
            == 202
        )
        wait_completed(client, session)
        events = client.get(path + "?compact=true").json()["events"]
        outputs = [e for e in events if e["kind"] == "text"]
        assert [e["output_id"] for e in outputs] == ["first", "last"]
        [completion] = [e for e in events if e["kind"] == "completed"]
        assert completion["final_output_ids"] == ["last"]
        assert completion["text"] == ""
        import sqlite3

        with sqlite3.connect(tmp_path / "xi.sqlite3") as database:
            assert database.execute("SELECT outcome_text FROM runs").fetchone() == (
                None,
            )
        replay = client.get(
            path + "/activity", params={"cursor": outputs[0]["id"]}
        ).json()["events"]
        assert outputs[1] in replay
        assert completion in replay


def test_compact_patch_inputs_expand_to_the_original_arguments(tmp_path: Path) -> None:
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/sessions/" + create_session(client, create_environment(client))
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

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        path, foreign = [
            "/api/sessions/" + create_session(client, env) for _ in range(2)
        ]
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


def test_limited_activity_loads_older_runs_by_cursor(tmp_path: Path) -> None:
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        path, foreign = [
            "/api/sessions/" + create_session(client, env) for _ in range(2)
        ]
        older, queued, latest = [
            client.post(path + "/messages", json={"prompt": task}).json()["run"]["id"]
            for task in ("Older", "Queued", "Latest")
        ]
        long_answer = "An older paragraph.\n" * 100
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute("UPDATE runs SET status='completed' WHERE id=?", (older,))
            db.execute(
                "INSERT INTO run_events(run_id,kind,text) VALUES (?, 'completed', '')",
                (older,),
            )
            db.executemany(
                "INSERT INTO run_events(run_id, kind, text) VALUES (?, 'text', ?)",
                [(older, long_answer)]
                + [(older, f"Old answer {i}") for i in range(109)]
                + [(latest, "New answer")],
            )
            db.execute(
                "INSERT INTO run_events(run_id, kind, text, repository) VALUES (?, 'diff', 'patch', 'repo')",
                (older,),
            )
            db.execute(
                "INSERT INTO run_events(run_id, kind, text) VALUES (?, 'text', 'Late old answer')",
                (older,),
            )

        data = client.get(
            path, params={"compact": True, "message_window": 1, "limit_activity": True}
        ).json()
        assert [run["id"] for run in data["runs"]] == [older, queued, latest]
        events = data["events"]
        assert [event["run_id"] for event in events if event["kind"] == "queued"] == [
            queued,
            latest,
        ]
        assert [e["text"] for e in events if e["kind"] == "text"] == ["New answer"]
        assert [e["run_id"] for e in events if e["kind"] == "diff"] == [older]

        query = {"run_ids": older}
        first = client.get(path + "/activity", params=query).json()
        assert len(first["events"]) == 100
        assert first["next_cursor"] == first["events"][-1]["id"]
        last = client.get(
            path + "/activity", params={**query, "cursor": first["next_cursor"]}
        ).json()
        assert last["next_cursor"] is None
        full_snapshot = client.get(path, params={"compact": True}).json()
        assert "conversation_start" not in full_snapshot
        full = full_snapshot["events"]
        assert full[-1]["id"] > events[-1]["id"]
        assert data["conversation_start"] == {
            "covered_run_ids": [queued, latest],
            "live_resume_cursor": full[-1]["id"],
        }
        expected = [e for e in full if e["run_id"] == older]
        assert any(event["text"] == long_answer for event in expected)
        assert first["events"] + last["events"] == [
            {**event, "text": "", "text_deferred": True}
            if event["text"] == long_answer
            else event
            for event in expected
        ]
        assert client.get(foreign + "/activity", params=query).json() == {
            "events": [],
            "next_cursor": None,
        }


def test_plain_watch_patch_counts_match_full_snapshot_and_stream(
    tmp_path: Path,
) -> None:
    import asyncio
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        sid = create_session(client, create_environment(client))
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


def test_patch_summary_keeps_raw_and_deferred_views(
    tmp_path: Path,
) -> None:
    import asyncio

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        sid = create_session(client, create_environment(client))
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
            asyncio.run(container.run_observations.record(RunId(rid), observation))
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

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        path, other = ["/api/sessions/" + create_session(client, env) for _ in range(2)]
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
                "INSERT INTO run_events(run_id,kind,text) VALUES (?, ?, ?)",
                [(old, "completed", "Done"), (failed, "failed", "Failed")],
            )
            db.executemany(
                "INSERT INTO run_events(run_id,kind,text,activity_id) VALUES(?, 'tool_call', 'shell', 1)",
                [(old,)] * 102,
            )
            db.execute(
                "INSERT INTO run_events(run_id,kind,text) VALUES(?, 'text','Conversation note')",
                (old,),
            )
            db.executemany(
                "INSERT INTO run_events(run_id,kind,text,activity_id) VALUES(?, 'tool_result', 'shell', ?)",
                [(failed, 1), (latest, 1), (old, 2)],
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
        detail = json.loads(marker["detail"])
        groups = detail.pop("groups")
        assert detail == {
            "calls": 102,
            "failed": 0,
            "cancelled": 0,
            "interrupted": 0,
        }
        assert len(groups) == 2
        assert groups[0]["calls"] == 102
        assert groups[0]["id"] == 1 and groups[0]["first_event_id"] == tools[0]["id"]
        assert groups[1] == {
            "id": 2,
            "first_event_id": tools[-1]["id"],
            "calls": 0,
            "failed": 0,
            "cancelled": 0,
            "interrupted": 0,
        }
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

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/sessions/" + create_session(client, create_environment(client))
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


def test_message_character_endpoint_bounds_and_scopes_history(tmp_path: Path) -> None:
    import asyncio

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        environment = create_environment(client)
        path, other = [
            "/api/sessions/" + create_session(client, environment) for _ in range(2)
        ]
        run = client.post(path + "/messages", json={"prompt": "Review"}).json()["run"]
        asyncio.run(
            container.run_observations.record(
                RunId(run["id"]), AgentText("**Plan** " * 200)
            )
        )
        event = client.get(path).json()["events"][-1]["id"]
        endpoint = "/message-characters"
        assert client.get(path + endpoint, params={"ids": event}).json() == {
            str(event): "alnp",
        }
        assert client.get(other + endpoint, params={"ids": event}).status_code == 404
        assert client.get(path + endpoint, params={"ids": 0}).status_code == 422
        assert (
            client.get(path + endpoint, params={"ids": [event] * 257}).status_code
            == 422
        )


def test_bucketed_search_is_opt_in_for_messages_and_instructions(
    tmp_path: Path,
) -> None:
    import asyncio

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        session = create_session(client, create_environment(client))
        path = "/api/sessions/" + session
        prompt = "".join(chr(0x4E00 + i) for i in range(320)) * 2
        run = client.post(path + "/messages", json={"prompt": prompt}).json()["run"]
        run_id = RunId(run["id"])
        asyncio.run(container.run_observations.record(run_id, AgentText(prompt)))
        event_id = client.get(path).json()["events"][-1]["id"]
        endpoint = path + "/message-characters"
        assert client.get(endpoint, params={"ids": event_id}).json() == {
            str(event_id): None
        }
        encoded = client.get(
            endpoint, params={"ids": event_id, "bucketed": True}
        ).json()[str(event_id)]
        assert encoded.startswith("~")

        persisted = asyncio.run(container.run_repository.get(run_id))
        assert persisted is not None
        instruction_id = persisted.initial_instruction.id.value
        body = {"ids": [instruction_id], "characters_only": True}
        endpoint = path + "/instruction-text"
        assert client.post(endpoint, json=body).json() == {instruction_id: None}
        assert client.post(endpoint, json={**body, "bucketed": True}).json() == {
            instruction_id: encoded,
        }


def test_run_history_pages_keep_the_original_snapshot_boundary(tmp_path: Path) -> None:
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        path = "/api/sessions/" + create_session(client, env)
        other = "/api/sessions/" + create_session(client, env)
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

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        path, foreign = [
            "/api/sessions/" + create_session(client, env) for _ in range(2)
        ]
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


def test_history_rejects_cursors_and_event_ids_outside_storage_range(
    tmp_path: Path,
) -> None:
    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False),
        base_url="http://localhost",
        raise_server_exceptions=False,
    ) as client:
        sid = create_session(client, create_environment(client))
        path = f"/api/sessions/{sid}"
        past_end = 2**63
        past_start = -past_end - 1
        invalid_requests: list[tuple[str, dict[str, int]]] = [
            (path + "/activity", {"cursor": past_end}),
            (path + "/activity", {"cursor": past_start}),
            (path + "/events", {"cursor": past_end, "through": 1}),
            (f"{path}/events/{past_end}", {}),
            (f"{path}/events/{past_start}", {}),
            (f"{path}/patches/{past_end}", {}),
        ]
        for url, parameters in invalid_requests:
            response = client.get(url, params=parameters)
            assert response.status_code == 422, (url, response.text)

        replay = path + "/events?through=1"
        invalid = client.get(replay, headers={"last-event-id": str(past_end)})
        assert invalid.status_code == 400
        assert client.get(path + "/activity", params={"cursor": -1}).status_code == 200
        assert client.get(replay + "&cursor=-1").status_code == 200
        for reference in ("events/-1", "patches/0"):
            assert client.get(f"{path}/{reference}").status_code == 404
        boundary = client.get(replay, headers={"last-event-id": str(past_end - 1)})
        assert boundary.status_code == 200
        assert boundary.text == "event: replay_end\ndata: 1\n\n"


def test_interrupted_run_summarizes_tool_outcomes_without_discarding_history(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/sessions/" + create_session(client, create_environment(client))
        run = client.post(path + "/messages", json={"prompt": "Inspect"}).json()["run"]
        run_id = run["id"]
        command = json.dumps({"command": "x" * (65 * 1024)})
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.executemany(
                """INSERT INTO run_events (run_id, kind, text, detail, tool_call_id, activity_id)
                   VALUES (?, ?, 'shell', ?, ?, 1)""",
                [
                    (run_id, "tool_call", command, "one"),
                    (
                        run_id,
                        "tool_result",
                        '{"exit_code":1,"stdout":"","stderr":""}',
                        "one",
                    ),
                    (run_id, "tool_call", None, "two"),
                    (run_id, "tool_error", "Could not start", "two"),
                    (run_id, "tool_call", None, "three"),
                    (run_id, "tool_started", None, "three"),
                ],
            )
            db.execute("UPDATE runs SET status='running' WHERE id=?", (run_id,))
        active = client.get(path, params={"run_page": "latest"}).json()
        assert any(event["kind"] == "tool_call" for event in active["events"])
        assert not any(event["kind"] == "tool_history" for event in active["events"])

        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute(
                "UPDATE runs SET status='interrupted',outcome_text='Process stopped' WHERE id=?",
                (run_id,),
            )
            db.execute(
                """INSERT INTO run_events (run_id, kind, text, tool_call_id, activity_id)
                   VALUES (?, 'tool_interrupted', 'shell', 'three', 1)""",
                (run_id,),
            )
        snapshot = client.get(path, params={"run_page": "latest"}).json()
        tools = [
            event for event in snapshot["events"] if event["kind"].startswith("tool_")
        ]
        (summary,) = tools
        assert summary["kind"] == "tool_history" and summary["text"] == "7"
        detail = json.loads(summary["detail"])
        groups = detail.pop("groups")
        assert detail == {
            "calls": 3,
            "failed": 1,
            "cancelled": 0,
            "interrupted": 1,
        }
        assert groups == [
            {
                "id": 1,
                "first_event_id": next(
                    event["id"]
                    for event in active["events"]
                    if event["kind"] == "tool_call"
                ),
                "calls": 3,
                "failed": 1,
                "cancelled": 0,
                "interrupted": 1,
            }
        ]
        archived = client.get(
            path + f"/runs/{run_id}/tools", params={"through": summary["id"]}
        ).json()["events"]
        assert len(archived) == 7
        assert archived[0]["detail"] == command
        assert archived[-1]["kind"] == "tool_interrupted"


def test_conversation_pages_bound_payload_and_seek_without_loading_the_run_index(
    tmp_path: Path,
) -> None:
    import sqlite3

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        env = create_environment(client)
        path = "/api/sessions/" + create_session(client, env)
        runs = [
            client.post(
                path + "/messages", json={"prompt": f"Instruction {index}"}
            ).json()["run"]["id"]
            for index in range(66)
        ]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute("UPDATE runs SET status='completed'")
            db.execute("UPDATE runs SET status='running' WHERE id=?", (runs[0],))
            db.execute("UPDATE sessions SET active_run_id=?", (runs[0],))
            db.executemany(
                "INSERT INTO run_events(run_id, kind, text) VALUES (?, 'text', ?)",
                [(run, f"{i} " + "x" * 992) for run in runs for i in range(12)],
            )
            db.execute(
                "INSERT INTO run_events(run_id, kind, text) VALUES (?, 'completed', ?)",
                (runs[-1], "long answer " * 500),
            )
            db.execute(
                "INSERT INTO run_events(run_id, kind, text, repository) VALUES (?, 'diff', 'patch', 'repo')",
                (runs[0],),
            )
        latest = client.get(path, params={"run_page": "latest"}).json()
        page = latest["conversation_page"]
        assert page["total_runs"] == len(runs)
        assert page["active_run_id"] == runs[0]
        assert page["active_status"] == "running"
        assert latest["session_usage"]["missing_runs"] == len(runs)
        start = page["first_run_number"] - 1
        assert 0 < len(latest["runs"]) < 50
        assert [run["id"] for run in latest["runs"]] == runs[start:]
        assert set(event["run_id"] for event in latest["events"]) == {
            runs[0],
            *runs[start:],
        }
        assert any(event.get("text_deferred") for event in latest["events"])
        assert (
            next(event for event in latest["events"] if event["kind"] == "diff")["text"]
            == ""
        )
        assert (
            latest["conversation_start"]["live_resume_cursor"]
            == latest["events"][-1]["id"]
        )

        older = client.get(
            path, params={"run_page": "before", "run_anchor": runs[start]}
        ).json()
        old_start = older["conversation_page"]["first_run_number"] - 1
        assert [run["id"] for run in older["runs"]] == runs[old_start:start]
        assert older["conversation_start"]["live_resume_cursor"] == 0

        later = client.get(
            path, params={"run_page": "after", "run_anchor": runs[start - 1]}
        ).json()
        assert [run["id"] for run in later["runs"]] == runs[start:]
        target = client.get(
            path, params={"run_page": "at", "run_anchor": runs[8]}
        ).json()
        assert target["runs"][0]["id"] == runs[8]
        assert target["conversation_page"]["first_run_number"] == 9
        assert len(client.get(path).json()["runs"]) == len(runs)


def test_activity_group_ids_match_deferred_history_and_cursor_reads(
    tmp_path: Path,
) -> None:
    import asyncio
    import sqlite3

    from xi.application.run import AgentReasoning

    container = make_container(Settings(tmp_path), agent=RecordingAgent())
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/sessions/" + create_session(client, create_environment(client))
        run_id = client.post(path + "/messages", json={"prompt": "Task"}).json()["run"][
            "id"
        ]

        async def record_activity() -> None:
            run = RunId(run_id)
            async with container.transaction_scope():

                async def observe(
                    event: AgentReasoning | AgentText | ToolCall | ToolFinished,
                ) -> None:
                    await container.record_observation(RunObservation(run, event))

                await observe(ToolCall("shell", "x" * 70000, "a", ToolExecutionId("a")))
                await container.history_recorder.record(
                    run, "follow_up_accepted", "", "f"
                )
                await observe(AgentReasoning("Before delivery"))
                await observe(ToolCall("shell", "args", "b", ToolExecutionId("b")))
                await container.history_recorder.record(
                    run, "follow_up_delivered", "", "f"
                )
                await observe(AgentText("Another message before any activity"))
                await observe(ToolFinished("a", "shell", "failed", "failed"))
                await observe(AgentReasoning("After delivery"))
                await observe(ToolCall("shell", "args", "c", ToolExecutionId("c")))
                await observe(AgentText("Progress"))
                await observe(ToolFinished("b", "shell", "completed", "result"))
                await observe(ToolCall("shell", "args", "d", ToolExecutionId("d")))

        asyncio.run(record_activity())
        active = client.get(path, params={"run_page": "latest"}).json()["events"]
        by_kind = {event["kind"]: event for event in active}
        delivery_id = by_kind["follow_up_delivered"]["id"]
        assert all(
            "activity_id" not in by_kind[kind]
            for kind in ("follow_up_accepted", "follow_up_delivered", "text")
        )
        assert [
            event["activity_id"] for event in active if event["kind"] == "tool_call"
        ] == [1, 1, 2, 3]
        assert by_kind["tool_error"]["activity_id"] == 1
        assert by_kind["tool_result"]["activity_id"] == 1
        assert [
            event["activity_id"] for event in active if event["kind"] == "reasoning"
        ] == [1, 2]
        assert client.get(path + "/activity", params={"cursor": delivery_id}).json()[
            "events"
        ] == [event for event in active if event["id"] > delivery_id]
        with sqlite3.connect(tmp_path / "xi.sqlite3") as db:
            db.execute("UPDATE runs SET status='completed' WHERE id=?", (run_id,))
        snapshot = client.get(path, params={"run_page": "latest"}).json()["events"]
        marker = next(event for event in snapshot if event["kind"] == "tool_history")
        first_ids = {
            activity_id: min(
                event["id"]
                for event in active
                if event.get("activity_id") == activity_id
            )
            for activity_id in (1, 2, 3)
        }
        assert [
            (group["id"], group["first_event_id"], group["calls"], group["failed"])
            for group in json.loads(marker["detail"])["groups"]
        ] == [(1, first_ids[1], 2, 1), (2, first_ids[2], 1, 0), (3, first_ids[3], 1, 0)]
        archived = client.get(
            path + f"/runs/{run_id}/tools", params={"through": marker["id"]}
        ).json()["events"]
        assert archived == [
            event for event in active if event["kind"].startswith("tool_")
        ]

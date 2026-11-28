import io
import json
import sys
from collections.abc import Callable
from uuid import UUID

import httpx
import pytest
from xi_cli.cli import main

_SESSION = {
    "id": "s",
    "environment_id": "e",
    "environment_name": "Lab",
    "repositories": ["owner/repo"],
    "title": "Example",
    "created_at": "today",
    "deleting": False,
}
_RUN: dict[str, object] = {
    "id": "r",
    "status": "running",
    "created_at": "today",
    "prompt": "Investigate",
    "follow_ups": [],
}


def event(
    identifier: int, kind: str, text: str, run_id: str = "r"
) -> dict[str, object]:
    return {
        "id": identifier,
        "kind": kind,
        "text": text,
        "run_id": run_id,
        "repository": None,
        "detail": None,
    }


def serve(
    monkeypatch: pytest.MonkeyPatch, handle: Callable[[httpx.Request], httpx.Response]
) -> None:
    client_type = httpx.Client

    def client(*, base_url: str, timeout: float, trust_env: bool) -> httpx.Client:
        return client_type(
            base_url=base_url,
            timeout=timeout,
            trust_env=trust_env,
            transport=httpx.MockTransport(handle),
        )

    monkeypatch.setattr(httpx, "Client", client)


def test_send_from_stdin_and_resume_event_stream(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cursors: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            assert request.url.path == "/api/sessions/s/messages"
            body = json.loads(request.content)
            assert body["prompt"] == "first\nsecond\n"
            assert UUID(body["submission_id"]).version == 4
            return httpx.Response(202, json={"run": _RUN})
        if request.url.path.endswith("/events"):
            cursor = request.url.params["cursor"]
            cursors.append(cursor)
            entries = (
                [event(3, "text", "working")]
                if cursor == "2"
                else [
                    event(3, "text", "duplicate"),
                    event(4, "text", "other", "another"),
                    event(5, "completed", "done"),
                ]
            )
            return httpx.Response(
                200,
                text=": keepalive\n\n"
                + "".join(
                    "event: activity\ndata: " + json.dumps(item) + "\n\n"
                    for item in entries
                ),
            )
        assert request.url.path == "/api/sessions/s/run-history"
        assert request.url.params["run_id"] == "r"
        return httpx.Response(
            200,
            json={
                "session": _SESSION,
                "runs": [_RUN],
                "events": [
                    event(1, "started", "run started"),
                    event(2, "text", "other", "another"),
                ],
            },
        )

    serve(monkeypatch, handle)
    monkeypatch.setattr(sys, "stdin", io.StringIO("first\nsecond\n"))
    assert main(["--json", "send", "s", "-", "--wait"]) == 0
    assert cursors == ["2", "3"]
    assert [
        json.loads(line)["id"] for line in capsys.readouterr().out.splitlines()
    ] == [1, 3, 5]


def test_reports_terminal_failure_and_prints_shell_streams(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    output = event(1, "tool_result", "shell")
    output["detail"] = json.dumps(
        {"exit_code": 1, "stdout": "first\nsecond\n", "stderr": "bad\x1b[0m"}
    )
    serve(
        monkeypatch,
        lambda _: httpx.Response(
            200,
            json={
                "session": _SESSION,
                "runs": [{**_RUN, "status": "failed"}],
                "events": [output, event(2, "failed", "task failed")],
            },
        ),
    )
    assert main(["watch", "s"]) == 1
    assert (
        "exit 1\nstdout:\nfirst\nsecond\nstderr:\nbad\\u001b[0m"
        in capsys.readouterr().out
    )


def test_uncertain_submission_can_be_retried_with_the_same_id(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    identifier = "ba9ca3fd-97d7-47f1-9a42-18b534d662bb"
    attempts: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/sessions/s/runs/r/follow-ups"
        attempts.append(json.loads(request.content)["submission_id"])
        raise httpx.ReadTimeout("read timeout")

    serve(monkeypatch, handle)
    assert (
        main(["send", "s", "hello", "--follow-up", "r", "--submission-id", identifier])
        == 1
    )
    assert attempts == [identifier]
    assert identifier in capsys.readouterr().err


def test_http_error_is_actionable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    serve(
        monkeypatch,
        lambda _: httpx.Response(409, json={"detail": "This run is not running."}),
    )
    assert main(["stop", "s", "r"]) == 1
    assert "409: This run is not running." in capsys.readouterr().err


def test_reviews_and_decides_only_the_selected_publication(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    proposal = {
        "id": "approval",
        "run_id": "r",
        "action": "pull_request",
        "repository": "owner/repo",
        "branch": "xi/work",
        "commit": "a" * 40,
        "base_branch": "main",
        "title": "Parser fix",
        "body": "Tested with pytest.",
    }
    scope = {key: proposal[key] for key in ("action", "repository", "branch")}
    posts: list[tuple[str, object]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posts.append((request.url.path, json.loads(request.content)))
            return httpx.Response(204)
        if request.url.path.endswith("/approval/diff"):
            return httpx.Response(
                200,
                json={
                    "base_commit": "b" * 40,
                    "commit": proposal["commit"],
                    "patch": "+changed\n",
                },
            )
        assert request.url.path == "/api/sessions/s/publication-approvals"
        return httpx.Response(200, json={"pending": [proposal], "grants": [scope]})

    serve(monkeypatch, handle)
    assert main(["approvals", "list", "s"]) == 0
    listed = capsys.readouterr().out
    assert "Pending approval" in listed and "Session grant: pull_request" in listed
    assert main(["--json", "approvals", "review", "s", "approval"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert (
        result["proposal"] == {**proposal, "can_grant": True}
        and result["diff"]["patch"] == "+changed\n"
    )
    assert main(["approvals", "decide", "s", "unknown", "once"]) == 1
    assert "no longer pending" in capsys.readouterr().err
    assert posts == []

    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    monkeypatch.setattr(sys, "stdin", Terminal("\n"))
    assert main(["approvals", "decide", "s", "approval"]) == 0
    feedback = capsys.readouterr()
    assert "Parser fix" in feedback.err and "No decision submitted" in feedback.out
    assert posts == []
    monkeypatch.setattr(sys, "stdin", io.StringIO("session\n"))
    assert main(["approvals", "decide", "s", "approval"]) == 1
    assert posts == []
    monkeypatch.setattr(sys, "stdin", Terminal("once\n"))
    assert main(["approvals", "decide", "s", "approval"]) == 0
    assert main(["approvals", "decide", "s", "approval", "deny"]) == 0
    assert (
        main(["approvals", "revoke", "s", "pull_request", "owner/repo", "xi/work"]) == 0
    )
    assert posts == [
        ("/api/sessions/s/publication-approvals/approval", {"decision": "once"}),
        ("/api/sessions/s/publication-approvals/approval", {"decision": "deny"}),
        ("/api/sessions/s/publication-approvals/revoke", scope),
    ]


@pytest.mark.parametrize("modern", [True, False])
def test_watch_resumes_without_replaying_history(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], modern: bool
) -> None:
    attempts = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        if request.url.path.endswith("/events"):
            assert request.url.params["cursor"] == "8"
            attempts += 1
            if attempts == 1:
                return httpx.Response(503)
            return httpx.Response(
                200, text="data: " + json.dumps(event(9, "completed", "done")) + "\n\n"
            )
        if request.url.path.endswith("/run-history"):
            assert request.url.params["cursor"] == "7"
            if not modern:
                return httpx.Response(404)
        entries = [event(8, "text", "new")]
        if not modern:
            entries.insert(0, event(7, "text", "already printed"))
        return httpx.Response(
            200, json={"session": _SESSION, "runs": [_RUN], "events": entries}
        )

    serve(monkeypatch, handle)
    delays: list[float] = []
    monkeypatch.setattr("xi_cli._watch.time.sleep", delays.append)
    assert main(["--json", "watch", "s", "r", "--after", "7"]) == 0
    assert [
        json.loads(line)["id"] for line in capsys.readouterr().out.splitlines()
    ] == [8, 9]
    assert attempts == 2 and delays == [1]


def test_interrupt_prints_a_cursor_and_keeps_json_output_clean(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/events"):
            raise KeyboardInterrupt
        return httpx.Response(
            200,
            json={
                "session": _SESSION,
                "runs": [_RUN],
                "events": [event(3, "text", "working")],
            },
        )

    serve(monkeypatch, handle)
    assert (
        main(["--api-url", "http://localhost:8888/api", "--json", "watch", "s"]) == 130
    )
    result = capsys.readouterr()
    assert json.loads(result.out)["id"] == 3
    assert (
        "xi --api-url http://localhost:8888/api --json watch s r --after 3"
        in result.err
    )


def test_wait_can_resume_an_accepted_run_when_history_is_temporarily_unavailable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    posts: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posts.append(request.url.path)
            return httpx.Response(202, json={"run": _RUN})
        return httpx.Response(503, json={"detail": "Temporarily unavailable"})

    serve(monkeypatch, handle)
    assert main(["send", "s", "Check", "--wait"]) == 1
    assert posts == ["/api/sessions/s/messages"]
    error = capsys.readouterr().err
    assert "watch s r --after 0" in error and "503" in error


@pytest.mark.parametrize("failure", ["gateway", "timeout", "interrupt", "malformed"])
def test_send_exposes_the_generated_retry_key_after_an_uncertain_response(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], failure: str
) -> None:
    submissions: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        submissions.append(json.loads(request.content)["submission_id"])
        if len(submissions) > 1:
            return httpx.Response(202, json={"run": _RUN})
        if failure == "gateway":
            return httpx.Response(504, json={"detail": "Upstream timed out."})
        if failure == "timeout":
            return httpx.Response(408)
        if failure == "interrupt":
            raise KeyboardInterrupt
        return httpx.Response(202, content=b"partial")

    serve(monkeypatch, handle)
    command = ["--json", "send", "s", "private instruction"]
    assert main(command) == (130 if failure == "interrupt" else 1)
    output = capsys.readouterr()
    assert output.out == "" and "private instruction" not in output.err
    assert f"--submission-id {submissions[0]}" in output.err
    if failure == "gateway":
        assert "504: Upstream timed out." in output.err
    assert main([*command, "--submission-id", submissions[0]]) == 0
    assert len(submissions) == 2 and submissions[0] == submissions[1]
    assert json.loads(capsys.readouterr().out)["run_id"] == "r"


def test_send_preserves_a_definitive_conflict(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    serve(monkeypatch, lambda _: httpx.Response(409, json={"detail": "Run ended."}))
    assert main(["send", "s", "Review", "--follow-up", "r"]) == 1
    assert capsys.readouterr().err == "xi: API returned 409: Run ended.\n"


@pytest.mark.parametrize("as_json", [False, True])
def test_show_requests_run_previews_only_for_terminal_output(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], as_json: bool
) -> None:
    # Old servers can return the original prompt even when previews are requested.
    prompt = "x" * 119 + "\t\n" + "later part of the instruction"

    def handle(request: httpx.Request) -> httpx.Response:
        expected = (
            {} if as_json else {"include_events": "false", "run_previews": "true"}
        )
        assert dict(request.url.params) == expected
        return httpx.Response(
            200,
            json={
                "session": _SESSION,
                "runs": [{**_RUN, "prompt": prompt}],
                "events": [],
            },
        )

    serve(monkeypatch, handle)
    assert main([*(["--json"] if as_json else []), "show", "s"]) == 0
    out = capsys.readouterr().out
    if as_json:
        assert json.loads(out)["runs"][0]["prompt"] == prompt
    else:
        assert out.endswith("r\trunning\t" + "x" * 119 + " \n")


def test_watch_drains_pages_then_follows_replaced_progress_from_the_snapshot_boundary(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/run-history"):
            assert request.url.params["page_size"] == "64"
            return httpx.Response(
                200,
                json={
                    "session": _SESSION,
                    "runs": [_RUN],
                    "events": [event(1, "started", "Ready")],
                    "history_through": 4,
                },
            )
        if request.url.params.get("through") == "4":
            assert path.endswith("/events") and request.url.params["cursor"] == "1"
            return httpx.Response(
                200,
                text="event: activity\ndata: "
                + json.dumps(event(3, "text", "Next"))
                + "\n\nevent: replay_end\ndata: 4\n\n",
            )
        assert path.endswith("/events") and request.url.params["cursor"] == "4"
        return httpx.Response(
            200, text="data: " + json.dumps(event(5, "completed", "Done")) + "\n\n"
        )

    serve(monkeypatch, handle)
    assert main(["--json", "watch", "s"]) == 0
    assert [json.loads(s)["id"] for s in capsys.readouterr().out.splitlines()] == [
        1,
        3,
        5,
    ]


def test_watch_reports_the_last_printed_event_when_a_later_history_page_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/run-history"):
            return httpx.Response(
                200,
                json={
                    "session": _SESSION,
                    "runs": [{**_RUN, "status": "completed"}],
                    "events": [event(18, "text", "Kept")],
                    "history_through": 100,
                },
            )
        return httpx.Response(503)

    delays: list[float] = []
    monkeypatch.setattr("xi_cli._watch.time.sleep", delays.append)
    serve(monkeypatch, handle)
    assert main(["--json", "watch", "s"]) == 1
    out = capsys.readouterr()
    assert json.loads(out.out)["id"] == 18
    assert "xi --json watch s r --after 18" in out.err


def test_watch_reconnects_a_truncated_finite_replay_without_reprinting_events(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cursors: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/run-history"):
            return httpx.Response(
                200,
                json={
                    "session": _SESSION,
                    "runs": [{**_RUN, "status": "completed"}],
                    "events": [event(1, "started", "Begin")],
                    "history_through": 3,
                },
            )
        cursors.append(request.url.params["cursor"])
        records = (
            [event(2, "text", "Progress")]
            if len(cursors) == 1
            else [event(3, "completed", "Done")]
        )
        body = "".join(
            "event: activity\ndata: " + json.dumps(e) + "\n\n" for e in records
        )
        return httpx.Response(
            200,
            text=body + ("event: replay_end\ndata: 3\n\n" if len(cursors) > 1 else ""),
        )

    sleeps: list[float] = []
    monkeypatch.setattr("xi_cli._watch.time.sleep", sleeps.append)
    serve(monkeypatch, handle)
    assert main(["--json", "watch", "s"]) == 0
    assert cursors == ["1", "2"] and sleeps == [1]
    assert [json.loads(s)["id"] for s in capsys.readouterr().out.splitlines()] == [
        1,
        2,
        3,
    ]


@pytest.mark.parametrize(
    "status, label",
    [("running", "Awaiting delivery"), ("interrupted", "Not delivered")],
)
def test_show_run_reads_only_the_selected_instructions(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    status: str,
    label: str,
) -> None:
    run = {
        **_RUN,
        "status": status,
        "follow_ups": [
            {"id": "one", "prompt": "Delivered input", "delivered": True},
            {
                "id": "two",
                "prompt": "Keep both lines\nand control \x1b",
                "delivered": False,
            },
        ],
    }

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET" and request.url.path == "/api/sessions/s/runs/r"
        return httpx.Response(200, json=run)

    serve(monkeypatch, handle)
    assert main(["show", "s", "r"]) == 0
    out = capsys.readouterr().out
    assert (
        "Instruction:\nInvestigate" in out
        and "Follow-up (Delivered):\nDelivered input" in out
    )
    assert f"Follow-up ({label}):\nKeep both lines\nand control \\u001b" in out
    assert main(["--json", "show", "s", "r"]) == 0
    assert json.loads(capsys.readouterr().out) == run


def test_watch_announces_an_actual_approval_without_a_matching_tool_name(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def history(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "session": _SESSION,
                "runs": [{**_RUN, "status": "completed"}],
                "events": [
                    event(1, "tool_call", "push"),
                    event(2, "tool_call", "external_job"),
                    event(3, "approval_requested", "Approval requested."),
                    event(4, "completed", "Done"),
                ],
            },
        )

    serve(monkeypatch, history)
    assert main(["watch", "s"]) == 0
    output = capsys.readouterr().out
    assert output.count("xi approvals list s") == 1
    assert output.index("[approval_requested]") < output.index("xi approvals list s")

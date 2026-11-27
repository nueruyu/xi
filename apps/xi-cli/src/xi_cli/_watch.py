import json
import shlex
import sys
import time
from collections.abc import Iterable, Iterator
from typing import cast
from urllib.parse import quote

import httpx
from xi_core.application.session import GetSessionResponse, SessionTimelineEntryDTO

_GATEWAY_ERRORS = {502, 503, 504}
_TERMINAL = {"completed", "failed", "stopped", "cancelled", "interrupted"}


def terminal_text(value: str) -> str:
    """Leave newlines and tabs readable without interpreting tool output as terminal controls."""
    return "".join(
        c if c in "\n\t" or c.isprintable() else f"\\u{ord(c):04x}" for c in value
    )


def _events(lines: Iterable[str]) -> Iterator[SessionTimelineEntryDTO]:
    data: list[str] = []
    for line in lines:
        if line.startswith("data:"):
            data.append(line[5:].removeprefix(" "))
        elif line == "" and data:
            yield SessionTimelineEntryDTO.model_validate_json("\n".join(data))
            data.clear()


def _shell_detail(event: SessionTimelineEntryDTO) -> str:
    detail = event.detail or ""
    try:
        value: object = json.loads(detail)
        if isinstance(value, str):
            value = json.loads(value)
    except ValueError:
        return detail
    if not isinstance(value, dict):
        return detail
    data = cast(dict[str, object], value)
    command = data.get("command")
    if event.kind == "tool_call" and isinstance(command, str):
        return "$ " + command
    if event.kind == "tool_progress":
        lines: list[str] = []
        for name in ("stdout", "stderr"):
            stream = data.get(name)
            if isinstance(stream, str) and stream.rstrip():
                lines.append(f"{name}: {stream.rstrip().splitlines()[-1]}")
        return "\n".join(lines)
    if event.kind == "tool_result" and isinstance(data.get("exit_code"), int):
        parts = [f"exit {data['exit_code']}"]
        for name in ("stdout", "stderr"):
            stream = data.get(name)
            if isinstance(stream, str) and stream:
                parts.append(f"{name}:\n{stream.rstrip(chr(10))}")
        return "\n".join(parts)
    return detail


def _print_event(
    event: SessionTimelineEntryDTO, as_json: bool, session_id: str
) -> None:
    if as_json:
        print(json.dumps(event.model_dump()), flush=True)
        return
    text = event.text
    if event.kind == "run_diff" and event.detail == "workspace":
        text = f"{event.repository} (same as workspace diff)"
    elif event.kind in {"diff", "run_diff"}:
        lines = (
            event.diff_lines if event.diff_lines is not None else len(text.splitlines())
        )
        text = f"{event.repository or ''} ({lines} diff lines)"
    if event.detail and event.kind in {
        "tool_call",
        "tool_result",
        "tool_error",
        "tool_progress",
    }:
        text += "\n" + (_shell_detail(event) if event.text == "shell" else event.detail)
    if event.kind == "tool_call" and event.text in {"push", "create_pull_request"}:
        command = shlex.join(["xi", "approvals", "list", session_id])
        text += (
            f"\nCheck pending publication requests with {command} in another terminal."
        )
    print(terminal_text(f"[{event.kind}] {text}"), flush=True)


def _follow(
    client: httpx.Client, path: str, run_id: str, cursor: int, as_json: bool
) -> Iterator[SessionTimelineEntryDTO]:
    failures = 0
    while True:
        try:
            with client.stream(
                "GET",
                f"{path}/events",
                params={
                    "cursor": cursor,
                    "run_id": run_id,
                    "summarize_patches": not as_json,
                },
                headers={"Accept": "text/event-stream"},
            ) as stream:
                if not stream.is_success:
                    stream.read()
                    stream.raise_for_status()
                for event in _events(stream.iter_lines()):
                    if event.id <= cursor:
                        continue
                    cursor = event.id
                    failures = 0
                    yield event
        except httpx.HTTPStatusError as error:
            if error.response.status_code not in _GATEWAY_ERRORS:
                raise
        except httpx.TransportError:
            pass
        failures += 1
        if failures > 3:
            return
        time.sleep(failures)


def _resume_hint(
    client: httpx.Client, session_id: str, run_id: str, as_json: bool, cursor: int
) -> str:
    command = ["xi"]
    url = client.base_url
    if (
        str(url).rstrip("/") != "http://127.0.0.1:8000/api"
        and not url.userinfo
        and not url.query
    ):
        command.extend(["--api-url", str(url).rstrip("/")])
    if as_json:
        command.append("--json")
    command.extend(["watch", session_id, run_id, "--after", str(cursor)])
    return "Resume on the same API with " + shlex.join(command)


def _history(
    client: httpx.Client, path: str, run_id: str | None, cursor: int, as_json: bool
) -> GetSessionResponse:
    params = {"run_id": run_id} if run_id is not None else {}
    if not as_json:
        params["summarize_patches"] = "true"
    if cursor:
        params["cursor"] = str(cursor)
    response = client.get(f"{path}/run-history", params=params)
    if response.status_code == 404:
        # Older servers only offer the complete session snapshot.
        response = client.get(path)
    response.raise_for_status()
    return GetSessionResponse.model_validate_json(response.content)


def watch(
    client: httpx.Client,
    session_id: str,
    run_id: str | None,
    as_json: bool,
    after: int = 0,
) -> int:
    if not 0 <= after < 2**63:
        raise ValueError("The event ID must be a nonnegative 64-bit integer.")
    path = f"sessions/{quote(session_id, safe='')}"
    try:
        snapshot = _history(client, path, run_id, after, as_json)
    except (httpx.TransportError, httpx.HTTPStatusError, KeyboardInterrupt) as error:
        if (
            isinstance(error, httpx.HTTPStatusError)
            and error.response.status_code not in _GATEWAY_ERRORS
        ):
            raise
        if run_id is not None:
            print(
                terminal_text(_resume_hint(client, session_id, run_id, as_json, after)),
                file=sys.stderr,
            )
        raise
    if run_id is None and snapshot.runs:
        run_id = snapshot.runs[-1].id
    run = next((run for run in snapshot.runs if run.id == run_id), None)
    if run is None:
        raise ValueError(
            "Run not found in this session." if run_id else "This session has no runs."
        )
    cursor = after

    try:
        for event in snapshot.events:
            if event.id > cursor:
                if event.run_id == run.id:
                    _print_event(event, as_json, session_id)
                cursor = event.id
        if run.status in _TERMINAL:
            return int(run.status != "completed")

        for event in _follow(client, path, run.id, cursor, as_json):
            if event.run_id == run.id:
                _print_event(event, as_json, session_id)
                if event.kind in _TERMINAL:
                    return int(event.kind != "completed")
            cursor = event.id
    except KeyboardInterrupt:
        print(
            terminal_text(_resume_hint(client, session_id, run.id, as_json, cursor)),
            file=sys.stderr,
        )
        raise
    raise ValueError(
        "Lost the activity stream. "
        + _resume_hint(client, session_id, run.id, as_json, cursor)
    )

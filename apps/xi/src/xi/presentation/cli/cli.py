import argparse
import json
import os
import sys
from collections.abc import Sequence
from importlib.metadata import version
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx

from ...application.environment import ListEnvironmentsResponse
from ...application.run import RunDTO, SendMessageResponse
from ...application.session import (
    CreateSessionResponse,
    GetSessionResponse,
    ListSessionsResponse,
    SessionDTO,
    SessionRunIndexResponse,
)
from ._approvals import approvals, approvals_parser
from ._watch import terminal_text, watch


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xi", description="Work with coding sessions on a running xi API."
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('xi')}"
    )
    parser.add_argument(
        "--api-url",
        default=os.environ.get("XI_API_URL", "http://127.0.0.1:8000/api"),
        help="API base URL (default: XI_API_URL or the local API)",
    )
    parser.add_argument(
        "--json", action="store_true", help="write JSON; watch emits one event per line"
    )
    commands = parser.add_subparsers(dest="command")
    approvals_parser(
        commands.add_parser("approvals", help="review and manage publication requests")
    )
    commands.add_parser("environments", help="list environments")
    commands.add_parser("sessions", help="list sessions")
    new = commands.add_parser("new", help="open a session in an environment")
    new.add_argument("environment")
    new.add_argument("--title")
    rename = commands.add_parser("rename", help="rename a session")
    rename.add_argument("session")
    rename.add_argument("title")
    show = commands.add_parser(
        "show", help="list runs or inspect the instructions for one run"
    )
    show.add_argument("session")
    show.add_argument(
        "run", nargs="?", help="run ID to inspect, including follow-up delivery"
    )
    send = commands.add_parser(
        "send", help="queue an instruction or add a follow-up to a running task"
    )
    send.add_argument("session")
    send.add_argument(
        "prompt", help="instruction text, or '-' to read from standard input"
    )
    send.add_argument(
        "--follow-up", metavar="RUN", help="deliver the instruction to a running task"
    )
    send.add_argument(
        "--wait", action="store_true", help="watch the submitted run until it ends"
    )
    send.add_argument(
        "--submission-id", type=UUID, help="reuse the same ID to safely retry delivery"
    )
    follow = commands.add_parser(
        "watch", help="read a run's history and follow it to completion"
    )
    follow.add_argument("session")
    follow.add_argument("run", nargs="?", help="run ID (default: latest run)")
    follow.add_argument(
        "--after",
        type=int,
        default=0,
        metavar="EVENT_ID",
        help="resume after this activity event ID",
    )
    for action, description in (
        ("stop", "stop a running task"),
        ("cancel", "cancel a queued task"),
    ):
        command = commands.add_parser(action, help=description)
        command.add_argument("session")
        command.add_argument("run")
    return parser


def _print(as_json: bool, data: object, lines: Sequence[str]) -> None:
    if as_json:
        print(json.dumps(data))
    else:
        for line in lines:
            print(terminal_text(line))


def _one_line(value: str) -> str:
    return " ".join(value.split())[:120]


def _session_title(session: SessionDTO) -> str:
    return session.title or session.summary_title or "New session"


def _execute(client: httpx.Client, args: argparse.Namespace) -> int:
    if args.command == "environments":
        data = ListEnvironmentsResponse.model_validate_json(
            client.get("environments").raise_for_status().content
        )
        rows = [
            f"{e.id}\t{_one_line(e.name)}\t{', '.join(e.repositories)}"
            for e in data.environments
        ]
        _print(
            args.json,
            data.model_dump(),
            rows or ["No environments. Create one in the workbench."],
        )
        return 0
    if args.command == "sessions":
        sessions = ListSessionsResponse.model_validate_json(
            client.get("sessions").raise_for_status().content
        )
        rows = [
            f"{s.id}\t{s.work_state or 'idle'}\t{_one_line(_session_title(s))}"
            for s in sessions.sessions
        ]
        _print(args.json, sessions.model_dump(), rows or ["No sessions."])
        return 0
    if args.command == "new":
        response = client.post(
            "sessions", json={"environment_id": args.environment, "title": args.title}
        )
        new = CreateSessionResponse.model_validate_json(
            response.raise_for_status().content
        )
        _print(args.json, new.model_dump(), [new.session.id])
        return 0

    path = "sessions/" + quote(args.session, safe="")
    if args.command == "approvals":
        result, lines = approvals(client, path, args)
        _print(args.json, result, lines)
        return 0
    if args.command == "rename":
        response = client.patch(path, json={"title": args.title}).raise_for_status()
        session = SessionDTO.model_validate_json(response.content)
        _print(args.json, session.model_dump(), [_session_title(session)])
        return 0
    if args.command == "show":
        if args.run is not None:
            response = client.get(
                f"{path}/runs/{quote(args.run, safe='')}"
            ).raise_for_status()
            run = RunDTO.model_validate_json(response.content)
            rows = [f"{run.id}\t{run.status}", "Instruction:", run.prompt]
            pending = (
                "Awaiting delivery"
                if run.status in {"queued", "running", "stopping"}
                else "Not delivered"
            )
            for follow_up in run.follow_ups:
                label = "Delivered" if follow_up.delivered else pending
                rows.extend(["", f"Follow-up ({label}):", follow_up.prompt])
            _print(args.json, run.model_dump(), rows)
            return 0
        detail = (
            GetSessionResponse.model_validate_json(
                client.get(path).raise_for_status().content
            )
            if args.json
            else SessionRunIndexResponse.model_validate_json(
                client.get(f"{path}/run-index").raise_for_status().content
            )
        )
        rows = [
            f"{_one_line(_session_title(detail.session))} ({detail.session.id})",
            f"Environment: {_one_line(detail.session.environment_name)}",
            ", ".join(detail.session.repositories),
        ]
        if detail.summary is not None:
            rows.extend(["", "Session summary", detail.summary.content, ""])
        rows.extend(f"{r.id}\t{r.status}\t{_one_line(r.prompt)}" for r in detail.runs)
        _print(args.json, detail.model_dump(), rows)
        return 0
    if args.command == "watch":
        return watch(client, args.session, args.run, args.json, args.after)
    if args.command == "send":
        prompt = sys.stdin.read(100_001) if args.prompt == "-" else args.prompt
        if not prompt.strip() or len(prompt) > 100_000:
            raise ValueError(
                "Provide a nonempty instruction of at most 100,000 characters."
            )
        submission = str(args.submission_id or uuid4())
        run_id = args.follow_up
        endpoint = (
            f"{path}/runs/{quote(run_id, safe='')}/follow-ups"
            if run_id
            else f"{path}/messages"
        )
        retry_hint = (
            "Delivery could not be confirmed. Repeat the same send command "
            f"with --submission-id {submission}."
        )
        try:
            response = client.post(
                endpoint, json={"prompt": prompt, "submission_id": submission}
            )
            response.raise_for_status()
            if run_id is None:
                run_id = SendMessageResponse.model_validate_json(
                    response.content
                ).run.id
        except httpx.HTTPStatusError as error:
            if error.response.is_server_error or error.response.status_code == 408:
                print(retry_hint, file=sys.stderr)
            raise
        except KeyboardInterrupt:
            print(retry_hint, file=sys.stderr)
            raise
        except (httpx.TransportError, ValueError) as error:
            raise ValueError(retry_hint) from error
        if args.wait:
            return watch(client, args.session, run_id, args.json)
        _print(args.json, {"run_id": run_id, "submission_id": submission}, [run_id])
        return 0
    client.post(
        f"{path}/runs/{quote(args.run, safe='')}/{args.command}"
    ).raise_for_status()
    _print(
        args.json,
        {"run_id": args.run, "requested": args.command},
        [f"{args.command.capitalize()} requested for {args.run}."],
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        with httpx.Client(
            base_url=args.api_url.rstrip("/") + "/", timeout=25.0, trust_env=False
        ) as client:
            return _execute(client, args)
    except KeyboardInterrupt:
        return 130
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", exc.response.reason_phrase)
        except (AttributeError, ValueError):
            detail = exc.response.reason_phrase
        message = f"API returned {exc.response.status_code}: {detail}"
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
        message = str(error)
    print(terminal_text("xi: " + message), file=sys.stderr)
    return 1

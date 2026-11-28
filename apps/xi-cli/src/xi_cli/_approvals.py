import argparse
import shlex
import sys
from textwrap import indent
from urllib.parse import quote

import httpx
from xi_core.application.publication import PublicationApprovalsDTO, PublicationDiffDTO

from ._watch import terminal_text


def approvals_parser(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="approval_action", required=True)
    listing = actions.add_parser(
        "list", help="list pending requests and session grants"
    )
    listing.add_argument("session")
    review = actions.add_parser(
        "review", help="inspect the proposed commit and its patch"
    )
    review.add_argument("session")
    review.add_argument("request")
    decide = actions.add_parser("decide", help="respond to one pending request")
    decide.add_argument("session")
    decide.add_argument("request")
    decide.add_argument(
        "decision",
        nargs="?",
        choices=("once", "session", "deny"),
        help="omit in a terminal to choose interactively",
    )
    revoke = actions.add_parser(
        "revoke", help="revoke one grant for a repository and branch"
    )
    revoke.add_argument("session")
    revoke.add_argument("action", choices=("read", "push", "pull_request"))
    revoke.add_argument("repository")
    revoke.add_argument("branch", nargs="?", default="")


def approvals(
    client: httpx.Client, path: str, args: argparse.Namespace
) -> tuple[object, list[str]]:
    endpoint = f"{path}/publication-approvals"
    if args.approval_action == "revoke":
        scope = {
            "action": args.action,
            "repository": args.repository,
            "branch": args.branch,
        }
        client.post(f"{endpoint}/revoke", json=scope).raise_for_status()
        return scope, [
            f"Revoked session permission for {args.action} on {args.repository} ({args.branch})."
        ]

    state = PublicationApprovalsDTO.model_validate_json(
        client.get(endpoint).raise_for_status().content
    )
    if args.approval_action == "list":
        lines = [
            f"Pending {item.id}  {item.action} on {item.repository}"
            + (f" ({item.branch})  commit {item.commit}" if item.commit else "")
            for item in state.pending
        ]
        lines.extend(
            f"Session grant: {scope.action} on {scope.repository} ({scope.branch})"
            for scope in state.grants
        )
        return state.model_dump(), lines or ["No pending requests or session grants."]

    proposal = next((item for item in state.pending if item.id == args.request), None)
    if proposal is None:
        raise ValueError(
            "This publication request is no longer pending in this session."
        )
    request_path = f"{endpoint}/{quote(proposal.id, safe='')}"
    summary = [
        f"Request {proposal.id}  run {proposal.run_id}",
        f"{proposal.action} on {proposal.repository} ({proposal.branch})",
        *([f"Commit: {proposal.commit}"] if proposal.commit else []),
    ]
    if proposal.base_branch is not None:
        summary.append(f"PR base: {proposal.base_branch}")
    if proposal.title is not None:
        summary.append(f"PR title: {proposal.title}")
    if proposal.body:
        summary.append("PR body:\n" + indent(proposal.body, "  "))

    if args.approval_action == "review":
        if not proposal.commit:
            return {"proposal": proposal.model_dump()}, summary
        diff = PublicationDiffDTO.model_validate_json(
            client.get(f"{request_path}/diff").raise_for_status().content
        )
        return {"proposal": proposal.model_dump(), "diff": diff.model_dump()}, [
            *summary,
            f"Compared with: {diff.base_commit}",
            diff.patch or "Empty patch.",
        ]

    decision: str | None = args.decision
    if decision is None:
        if args.json or not sys.stdin.isatty():
            raise ValueError(
                "Specify once, session or deny for a non-interactive decision."
            )
        for line in summary:
            print(terminal_text(line), file=sys.stderr)
        if proposal.commit:
            review_command = shlex.join(
                ["xi", "approvals", "review", args.session, proposal.id]
            )
            print(
                terminal_text(f"Inspect the patch with {review_command}."),
                file=sys.stderr,
            )
        print(
            "Type once to allow this request, session to allow this action on this branch for the session, or deny. Enter leaves it pending: "
            if proposal.can_grant
            else "Type once or deny. Enter leaves it pending: ",
            end="",
            flush=True,
            file=sys.stderr,
        )
        decision = sys.stdin.readline().strip()
        if not decision:
            return {"submitted": False}, ["No decision submitted."]
        if decision not in {"once", "session", "deny"}:
            raise ValueError("Unknown decision. The request was left pending.")
    if decision == "session" and not proposal.can_grant:
        raise ValueError("This policy requires a decision for each operation.")
    client.post(request_path, json={"decision": decision}).raise_for_status()
    return {"request_id": proposal.id, "decision": decision}, [
        f"Recorded {decision} for request {proposal.id}."
    ]

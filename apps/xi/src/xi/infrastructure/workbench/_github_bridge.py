import json
import platform
import shutil
from http import HTTPStatus
from pathlib import Path

import httpx
from pydantic import ValidationError
from xi_github import (
    GIT_SERVICE,
    BranchPush,
    GitHubProxy,
    MetadataWrite,
    ProxyRequest,
    PullRequestCreation,
    RepositoryOperation,
    RepositoryRead,
)
from xi_sandbox import Sandbox
from xi_sandbox.guest_bridge import Reply, Request

from ...domain.publication import (
    MetadataProposal,
    PublicationProposal,
    PublicationTarget,
    PullRequestProposal,
    PushProposal,
    ReadProposal,
)
from ._guest_tools import BRIDGE_ROUTE_PREFIX
from ._paths import GUEST_BIN_DIRECTORY, GUEST_EXECUTABLE_MODE

_GIT_REMOTE_HELPER_PATH = f"{GUEST_BIN_DIRECTORY}/git-remote-xi"
_GITHUB_CLI_PATH = f"{GUEST_BIN_DIRECTORY}/gh"
_GIT_REMOTE_HELPER = (
    '#!/bin/sh\nexec git remote-http "$1" "http://127.0.0.1:${XI_GIT_PORT:?}'
    f"{BRIDGE_ROUTE_PREFIX}${{XI_SHELL_KEY:?}}/{GIT_SERVICE}/"
    '${2#https://github.com/}"\n'
).encode()


def publication_proposal(proposal: RepositoryOperation) -> PublicationProposal:
    match proposal:
        case RepositoryRead(repository):
            return ReadProposal(PublicationTarget(repository, ""))
        case BranchPush(repository, branch, commit, creating):
            return PushProposal(PublicationTarget(repository, branch), commit, creating)
        case MetadataWrite(repository, action, operation, changes, number, comment_id):
            return MetadataProposal(
                PublicationTarget(repository, number=number, comment_id=comment_id),
                action,
                operation,
                json.dumps(changes, ensure_ascii=False, indent=2),
            )
        case PullRequestCreation(repository, head, commit, base, title, body):
            return PullRequestProposal(
                PublicationTarget(repository, head), commit, base, title, body
            )


async def prepare_github_cli(env: Sandbox) -> None:
    await env.write(_GIT_REMOTE_HELPER_PATH, _GIT_REMOTE_HELPER)
    if (
        await env.execute(["chmod", GUEST_EXECUTABLE_MODE, _GIT_REMOTE_HELPER_PATH])
    ).exit_code:
        raise RuntimeError("Could not install Git transport.")
    arch = await env.execute(["sh", "-c", "command -v gh >/dev/null || uname -m"])
    binary = shutil.which("gh")
    if (
        binary
        and platform.system() == "Linux"
        and arch.stdout.strip().decode() == platform.machine()
    ):
        await env.copy_from_host(Path(binary), _GITHUB_CLI_PATH)
        if (
            await env.execute(["chmod", GUEST_EXECUTABLE_MODE, _GITHUB_CLI_PATH])
        ).exit_code:
            raise RuntimeError("Could not install GitHub CLI.")


class GitHubBridge:
    def __init__(self, proxy: GitHubProxy) -> None:
        self._proxy = proxy

    async def handle(
        self, request: Request, data: bytes, repository: str | None
    ) -> Reply:
        try:
            req = ProxyRequest(
                service=request.service,
                method=request.method,
                path=request.path,
                accept=request.headers.get("accept", ""),
                protocol=request.headers.get("git-protocol", ""),
                encoding=request.headers.get("content-encoding", ""),
            )
            result = await self._proxy.handle(req, data, repository=repository)
        except (ValidationError, KeyError, RecursionError) as error:
            raise ValueError("Invalid GitHub request.") from error
        except (httpx.HTTPError, RuntimeError):
            return Reply(
                HTTPStatus.BAD_GATEWAY,
                "text/plain",
                b"Check host GitHub authentication and connectivity.",
            )
        return Reply(result.status, result.content_type, result.data)

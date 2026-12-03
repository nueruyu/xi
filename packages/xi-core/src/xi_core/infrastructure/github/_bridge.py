import platform
import shutil
from pathlib import Path

import httpx
from pydantic import ValidationError

from ...environment import Environment
from ..guest_bridge import BIN, Reply, Request
from ._proxy import GitHubProxy
from ._proxy_protocol import ProxyRequest

SHELL_GITHUB_ENV = (
    "export GH_TOKEN=$XI_SHELL_KEY GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1; "
)


async def prepare_github_cli(env: Environment) -> None:
    helper = BIN + "/git-remote-xi"
    await env.write(
        helper,
        b'#!/bin/sh\nexec git remote-http "$1" "http://127.0.0.1:${XI_GIT_PORT:?}/_xi/${XI_SHELL_KEY:?}/git/${2#https://github.com/}"\n',
    )
    if (await env.execute(["chmod", "755", helper])).exit_code:
        raise RuntimeError("Could not install Git transport.")
    arch = await env.execute(["sh", "-c", "command -v gh >/dev/null || uname -m"])
    binary = shutil.which("gh")
    if (
        binary
        and platform.system() == "Linux"
        and arch.stdout.strip().decode() == platform.machine()
    ):
        await env.copy_from_host(Path(binary), BIN + "/gh")
        if (await env.execute(["chmod", "755", BIN + "/gh"])).exit_code:
            raise RuntimeError("Could not install GitHub CLI.")


class GitHubBridge:
    def __init__(self, proxy: GitHubProxy) -> None:
        self._proxy = proxy

    async def handle(
        self, request: Request, data: bytes, repository: str | None
    ) -> Reply:
        req = ProxyRequest(
            service=request.service,
            method=request.method,
            path=request.path,
            accept=request.accept,
            protocol=request.protocol,
            encoding=request.encoding,
        )
        try:
            result = await self._proxy.handle(req, data, repository=repository)
        except (ValidationError, KeyError, RecursionError) as error:
            raise ValueError("Invalid GitHub request.") from error
        except (httpx.HTTPError, RuntimeError):
            return Reply(
                502, "text/plain", b"Check host GitHub authentication and connectivity."
            )
        return Reply(result.status, result.content_type, result.data)

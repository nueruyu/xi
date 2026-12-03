import json
import os
from dataclasses import dataclass
from subprocess import DEVNULL
from typing import cast

from anyio import fail_after, run_process

from ._app import InstallationToken
from ._source import validate_repository

_GH_TIMEOUT_SECONDS = 300


async def _run_gh(*args: str, token: str) -> str:
    with fail_after(_GH_TIMEOUT_SECONDS):
        result = await run_process(
            ("gh", *args),
            check=False,
            # Diagnostics may contain credential-helper output.
            stderr=DEVNULL,
            env={
                **os.environ,
                "GH_TOKEN": token,
                "GH_HOST": "github.com",
                "GH_PROMPT_DISABLED": "1",
                "GIT_TERMINAL_PROMPT": "0",
            },
        )
    if result.returncode:
        raise RuntimeError(
            f"gh failed (exit {result.returncode}). Check host authentication and repository access."
        )
    return result.stdout.decode("utf-8", errors="replace").strip()


@dataclass(frozen=True, slots=True)
class GitHubPullRequest:
    url: str
    title: str


class GitHubPullRequests:
    async def create(
        self,
        repository: str,
        *,
        head: str,
        base: str,
        title: str,
        body: str,
        token: InstallationToken,
    ) -> GitHubPullRequest:
        validate_repository(repository)
        if not title.strip():
            raise ValueError("A pull request title is required.")
        args = (
            "--repo",
            repository,
            "--head",
            head,
            "--base",
            base,
        )
        existing = await _run_gh(
            "pr",
            "list",
            *args,
            "--state",
            "open",
            "--json",
            "url,title",
            token=await token((repository,), "read"),
        )
        matches = cast(list[dict[str, str]], json.loads(existing))
        if matches:
            return GitHubPullRequest(matches[0]["url"], matches[0]["title"])
        url = await _run_gh(
            "pr",
            "create",
            *args,
            f"--title={title.strip()}",
            f"--body={body}",
            token=await token((repository,), "pull_request"),
        )
        return GitHubPullRequest(url, title.strip())

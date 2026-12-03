import json
from dataclasses import dataclass
from typing import cast

from xi_git.host import host_command

from ._app import InstallationToken
from ._source import validate_repository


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
        existing = await host_command(
            "gh",
            "pr",
            "list",
            *args,
            "--state",
            "open",
            "--json",
            "url,title",
            extra_env={
                "GH_TOKEN": await token((repository,), "read"),
                "GH_HOST": "github.com",
                "GH_PROMPT_DISABLED": "1",
                "GIT_TERMINAL_PROMPT": "0",
            },
        )
        matches = cast(list[dict[str, str]], json.loads(existing))
        if matches:
            return GitHubPullRequest(matches[0]["url"], matches[0]["title"])
        url = await host_command(
            "gh",
            "pr",
            "create",
            *args,
            f"--title={title.strip()}",
            f"--body={body}",
            extra_env={
                "GH_TOKEN": await token((repository,), "pull_request"),
                "GH_HOST": "github.com",
                "GH_PROMPT_DISABLED": "1",
                "GIT_TERMINAL_PROMPT": "0",
            },
        )
        return GitHubPullRequest(url, title.strip())

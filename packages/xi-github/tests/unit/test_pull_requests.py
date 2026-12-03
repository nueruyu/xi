import os
from pathlib import Path

import pytest
from xi_github import GitHubPullRequest, GitHubPullRequests
from xi_github._pull_requests import _run_gh


async def test_reusing_a_pull_request_keeps_its_existing_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def read_token(repositories: tuple[str, ...], access: str) -> str:
        assert repositories == ("example/one",) and access == "read"
        return "read-only"

    async def command(*args: str, token: str) -> str:
        assert token == "read-only"
        assert args[:2] == ("pr", "list")
        assert args[-2:] == ("--json", "url,title")
        return (
            '[{"url":"https://github.com/example/one/pull/1","title":"Existing title"}]'
        )

    monkeypatch.setattr("xi_github._pull_requests._run_gh", command)
    assert await GitHubPullRequests().create(
        "example/one",
        head="xi/session-one",
        base="main",
        title="New title",
        body="Body",
        token=read_token,
    ) == GitHubPullRequest("https://github.com/example/one/pull/1", "Existing title")


async def test_gh_runner_uses_host_credentials_and_redacts_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    gh = tmp_path / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "version" ]; then\n'
        '  test "$GH_HOST" = github.com && test "$GH_TOKEN" = sample-token || exit 2\n'
        "  printf 'version 1\\n'; exit\n"
        "fi\n"
        'printf "%s\\n" "$GH_TOKEN" >&2\n'
        "exit 7\n"
    )
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", os.fspath(tmp_path), prepend=os.pathsep)

    assert await _run_gh("version", token="sample-token") == "version 1"
    with pytest.raises(RuntimeError, match=r"gh failed \(exit 7\)") as error:
        await _run_gh("fail", token="sample-token")
    assert "sample-token" not in str(error.value)

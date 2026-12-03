import pytest
from xi_github import GitHubPullRequest, GitHubPullRequests


async def test_reusing_a_pull_request_keeps_its_existing_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def read_token(repositories: tuple[str, ...], access: str) -> str:
        assert repositories == ("example/one",) and access == "read"
        return "read-only"

    async def command(*args: str, extra_env: dict[str, str]) -> str:
        assert extra_env["GH_TOKEN"] == "read-only"
        assert args[:3] == ("gh", "pr", "list")
        assert args[-2:] == ("--json", "url,title")
        return (
            '[{"url":"https://github.com/example/one/pull/1","title":"Existing title"}]'
        )

    monkeypatch.setattr("xi_github._pull_requests.host_command", command)
    assert await GitHubPullRequests().create(
        "example/one",
        head="xi/session-one",
        base="main",
        title="New title",
        body="Body",
        token=read_token,
    ) == GitHubPullRequest("https://github.com/example/one/pull/1", "Existing title")

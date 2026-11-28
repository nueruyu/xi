import subprocess
from pathlib import Path

import pytest
from xi_core.domain.environment import RepositorySource
from xi_core.infrastructure.github import (
    PreparedRepository,
    create_seed_bundle,
    push_bundle,
)


def _git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


async def test_publish_preserves_guest_commit_without_host_checkout(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    branch = _git("symbolic-ref", "--short", "HEAD", cwd=repo)
    base = _git("rev-parse", "HEAD", cwd=repo)
    host_bare, remote, guest = (
        tmp_path / name for name in ("host.git", "remote.git", "guest")
    )
    _git("clone", "--quiet", "--bare", str(repo), str(host_bare))
    _git("clone", "--quiet", "--bare", str(repo), str(remote))
    selected = PreparedRepository(
        RepositorySource("example/one"),
        host_bare,
        base,
        branch,
        "xi/session-example",
        "/workspace/example/one",
    )

    seed, bundle = tmp_path / "seed.bundle", tmp_path / "changes.bundle"
    await create_seed_bundle(selected, seed)
    _git("clone", "--quiet", "--branch", branch, str(seed), str(guest))
    _git("switch", "--quiet", "-c", selected.branch, cwd=guest)
    assert _git("rev-parse", "HEAD", cwd=guest) == base
    (guest / "work.py").write_text("answer = 42\n")
    _git("add", "work.py", cwd=guest)
    _git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.test",
        "commit",
        "-qm",
        "Work",
        cwd=guest,
    )
    sha = _git("rev-parse", "HEAD", cwd=guest)
    (guest / "uncommitted").write_text("not public")
    ref = f"refs/heads/{selected.branch}"
    _git("bundle", "create", str(bundle), f"{base}..{ref}", cwd=guest)

    pushed: list[str] = []

    async def push_to_local(target: PreparedRepository, revision: str) -> None:
        assert target == selected
        _git("push", "--quiet", str(remote), f"{revision}:{ref}", cwd=host_bare)
        pushed.append(revision)

    monkeypatch.setattr(
        "xi_core.infrastructure.github._repositories.push_commit", push_to_local
    )
    with pytest.raises(ValueError, match="selected commit"):
        await push_bundle(selected, bundle, expected_head=base)
    assert not pushed

    assert await push_bundle(selected, bundle, expected_head=sha) == sha
    assert pushed == [sha]
    assert _git("rev-parse", ref, cwd=remote) == sha
    assert _git("show", f"{ref}:work.py", cwd=remote) == "answer = 42"
    assert _git("ls-tree", "--name-only", ref, "--", "uncommitted", cwd=remote) == ""
    assert not (repo / "work.py").exists()


async def test_workspace_rejects_a_branch_that_changed_after_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import AsyncMock

    from xi_core.environment import Environment
    from xi_core.infrastructure.microsandbox import ActiveWorkspace

    repo = PreparedRepository(
        RepositorySource("example/one"),
        tmp_path / "origin.git",
        "a" * 40,
        "main",
        "xi/session-one",
        "/workspace/example/one",
    )
    environment = Environment(AsyncMock())
    workspace = ActiveWorkspace(environment, {repo.source.slug: repo})

    async def changed_head(_: ActiveWorkspace, selected: PreparedRepository) -> str:
        assert selected == repo
        return "c" * 40

    monkeypatch.setattr(ActiveWorkspace, "publishable_commit", changed_head)
    with pytest.raises(
        ValueError, match="branch changed after publication was requested"
    ):
        await workspace.push(repo, expected_commit="b" * 40)


async def test_reusing_a_pull_request_keeps_its_existing_title(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from xi_core.infrastructure.github import GitHubPullRequest, GitHubPullRequests

    async def read_token(repositories: tuple[str, ...], access: str) -> str:
        assert repositories == ("example/one",) and access == "read"
        return "read-only"

    repo = PreparedRepository(
        RepositorySource("example/one"),
        tmp_path / "origin.git",
        "a" * 40,
        "main",
        "xi/session-one",
        "/workspace/example/one",
        read_token,
    )

    async def command(*args: str, extra_env: dict[str, str]) -> str:
        assert extra_env["GH_TOKEN"] == "read-only"
        assert args[:3] == ("gh", "pr", "list")
        assert args[-2:] == ("--json", "url,title")
        return (
            '[{"url":"https://github.com/example/one/pull/1","title":"Existing title"}]'
        )

    monkeypatch.setattr(
        "xi_core.infrastructure.github._repositories.host_command", command
    )
    assert await GitHubPullRequests().create(
        repo, "New title", "Body"
    ) == GitHubPullRequest("https://github.com/example/one/pull/1", "Existing title")


async def test_review_diff_reads_the_proposed_commit_not_the_worktree(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from collections.abc import Sequence
    from unittest.mock import AsyncMock

    from xi_core.domain.publication import PublicationTarget, PushProposal
    from xi_core.domain.run import RunId
    from xi_core.environment import CommandResult, Environment
    from xi_core.infrastructure.github import GitHubPullRequests
    from xi_core.infrastructure.microsandbox import (
        ActiveWorkspace,
        MicrosandboxPublicationGateway,
        MicrosandboxWorkspaces,
    )

    source = RepositorySource("example/one")
    base = _git("rev-parse", "HEAD", cwd=repo)

    def commit(value: str) -> str:
        (repo / "tracked.txt").write_text(value + "\n")
        _git("add", "tracked.txt", cwd=repo)
        _git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.test",
            "commit",
            "-qm",
            value,
            cwd=repo,
        )
        return _git("rev-parse", "HEAD", cwd=repo)

    reviewed = commit("Proposed contents")
    commit("Later contents")
    (repo / "tracked.txt").write_text("Uncommitted contents\n")
    target = PublicationTarget(source.slug, "xi/session-one")
    prepared = PreparedRepository(
        source, tmp_path / "bare", base, "main", target.branch, str(repo)
    )
    environment = Environment(AsyncMock())

    async def execute(
        argv: Sequence[str], *, cwd: str, timeout: float, max_output_bytes: int
    ) -> CommandResult:
        result = subprocess.run(argv, cwd=cwd, capture_output=True, check=False)
        assert len(result.stdout) <= max_output_bytes
        return CommandResult(result.returncode, result.stdout, result.stderr)

    monkeypatch.setattr(environment, "execute", execute)
    workspaces = MicrosandboxWorkspaces(
        tmp_path, author_name="xi", author_email="xi@example.test"
    )
    workspace = ActiveWorkspace(environment, {source.slug: prepared})

    def attached(_: RunId) -> ActiveWorkspace:
        return workspace

    monkeypatch.setattr(workspaces, "attached", attached)
    preview = await MicrosandboxPublicationGateway(
        workspaces, GitHubPullRequests()
    ).review_diff(RunId("test"), PushProposal(target, reviewed))

    assert preview.base_commit == base
    assert "+Proposed contents" in preview.patch
    assert "Later contents" not in preview.patch
    assert "Uncommitted contents" not in preview.patch

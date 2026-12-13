import subprocess
from pathlib import Path

import pytest
from xi.domain.environment import RepositorySource
from xi.infrastructure.workbench._repositories import PreparedRepository


def _git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


async def test_review_diff_reads_the_proposed_commit_not_the_worktree(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from collections.abc import Sequence
    from unittest.mock import AsyncMock, create_autospec

    from xi.domain.publication import PublicationTarget, PushProposal
    from xi.domain.run import RunId
    from xi.infrastructure.workbench import (
        GitWorkspace,
        MicrosandboxWorkspaces,
        WorkspacePublicationDiffReader,
    )
    from xi_sandbox import CommandResult, Sandbox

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
    environment = Sandbox(AsyncMock())

    async def execute(
        argv: Sequence[str], *, cwd: str, timeout: float, max_output_bytes: int
    ) -> CommandResult:
        result = subprocess.run(argv, cwd=cwd, capture_output=True, check=False)
        assert len(result.stdout) <= max_output_bytes
        return CommandResult(result.returncode, result.stdout, result.stderr)

    monkeypatch.setattr(environment, "execute", execute)
    workspace = GitWorkspace(environment, {source.slug: prepared})

    workspaces = create_autospec(MicrosandboxWorkspaces, instance=True)
    workspaces.attached.return_value = workspace
    preview = await WorkspacePublicationDiffReader(workspaces).read(
        RunId("test"), PushProposal(target, reviewed)
    )

    assert preview.base_commit == base
    assert "+Proposed contents" in preview.patch
    assert "Later contents" not in preview.patch
    assert "Uncommitted contents" not in preview.patch

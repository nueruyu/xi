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

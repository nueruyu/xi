from pathlib import Path

import pytest
from xi_git import run_host_git
from xi_git.exceptions import GitCommandError


async def _commit(repo: Path, message: str) -> str:
    await run_host_git(
        "-c",
        "user.name=xi-test",
        "-c",
        "user.email=xi@test.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--allow-empty",
        "-m",
        message,
        cwd=repo,
    )
    return await run_host_git("rev-parse", "HEAD", cwd=repo)


async def test_push_reports_non_fast_forward_separately_from_authentication(
    repo: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    base = await run_host_git("rev-parse", "HEAD", cwd=repo)
    remote = tmp_path / "remote.git"
    await run_host_git("clone", "--bare", str(repo), str(remote))
    first = await _commit(repo, "First published change")
    ref = "refs/heads/xi/session-test"
    await run_host_git("push", str(remote), f"{first}:{ref}", cwd=repo)
    await run_host_git("switch", "--detach", base, cwd=repo)
    second = await _commit(repo, "Diverging change")

    with pytest.raises(GitCommandError) as caught:
        await run_host_git(
            "push",
            "--porcelain",
            str(remote),
            f"{second}:{ref}",
            cwd=repo,
            operation="Push GitHub branch",
        )

    assert caught.value.exit_code == 1
    assert "fast-forward" in str(caught.value)
    assert "fast-forward" in caplog.text
    assert str(remote) not in caplog.text

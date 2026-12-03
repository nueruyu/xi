import io
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from xi_git import repository as module
from xi_git.exceptions import GitError, OutputLimitExceeded
from xi_git.execution import CommandResult, GitExecution
from xi_git.repository import GitRepository, collect_diff, prepare_repository


@pytest.mark.parametrize("mode", ["success", "git_failure", "oversize"])
async def test_collect_diff(mode: str) -> None:
    environment = MagicMock(spec=GitExecution)
    environment.execute = AsyncMock(
        side_effect=[
            CommandResult(0, b"", b""),
            OutputLimitExceeded("output limit")
            if mode == "oversize"
            else CommandResult(
                1 if mode == "git_failure" else 0, b"patch\xff", b"git failed"
            ),
        ]
    )
    repository = GitRepository("/different/repo")
    if mode == "success":
        assert (
            await collect_diff(environment, repository, base_commit="a" * 40)
            == b"patch\xff"
        )
    else:
        with pytest.raises((GitError, OutputLimitExceeded)):
            await collect_diff(environment, repository, base_commit="a" * 40)
    assert environment.execute.await_args.kwargs == {
        "cwd": "/different/repo",
        "max_output_bytes": 5 * 1024 * 1024,
    }
    environment.copy_from_host.assert_not_called()


@pytest.mark.parametrize("baseline", ["", "HEAD", "x" * 40, "a" * 39])
async def test_missing_or_invalid_base_commit_rejected(baseline: str) -> None:
    environment = MagicMock(spec=GitExecution)
    with pytest.raises(GitError, match="base commit must be a full commit ID"):
        await collect_diff(environment, GitRepository("/repo"), base_commit=baseline)
    environment.execute.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [
        b"oid missing\n",
        b"oid tree 3\n",
        b"oid blob 4\nabc\n",
        b"oid blob 3\nab",
        b"oid blob 3\nabc!",
    ],
)
def test_batch_rejects_invalid_or_truncated_blobs(response: bytes) -> None:
    batch = MagicMock(spec=subprocess.Popen)
    batch.stdin = io.BytesIO()
    batch.stdout = io.BytesIO(response)
    with pytest.raises(GitError, match="Git batch blob"):
        module._read_blob(batch, b"oid", 3)
    assert batch.stdin.getvalue() == b"oid\n"


@pytest.mark.parametrize("path", ["relative", "/", "//", "/a/../b", "/a\0b"])
async def test_invalid_repository_destination(path: str) -> None:
    environment = MagicMock(spec=GitExecution)
    with pytest.raises(ValueError, match="repository path"):
        await prepare_repository(environment, Path("unused-source"), path=path)
    assert not environment.mock_calls

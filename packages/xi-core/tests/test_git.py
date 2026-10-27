import subprocess
import tarfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from xi_core import git as module
from xi_core.environment import CommandResult, Environment, EnvironmentOperationError
from xi_core.git import WorkspaceError, collect_diff, create_archive
from xi_core.workspace import Workspace


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        [
            "git",
            "-c",
            "user.name=xi-test",
            "-c",
            "user.email=xi@test.invalid",
            "-c",
            "commit.gpgsign=false",
            "-C",
            str(repo),
            *args,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def test_archive_contains_committed_files_only(repo: Path, tmp_path: Path) -> None:
    (repo / ".gitignore").write_text("ignored.txt\ntracked.txt\n")
    (repo / ".gitattributes").write_text(
        "excluded.txt export-ignore\ntests/ export-ignore\ntracked.txt export-subst\n"
    )
    (repo / "excluded.txt").write_text("must be included\n")
    (repo / "tests").mkdir()
    (repo / "tests/check.txt").write_text("test files must survive\n")
    (repo / "tracked.txt").write_text("$Format:%H$\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "export policy")
    (repo / "ignored.txt").write_text("not transferred\n")
    before_index = (repo / ".git/index").read_bytes()
    archive = tmp_path / "source.tar"
    create_archive(repo, archive)
    with tarfile.open(archive) as tar:
        assert set(tar.getnames()) == {
            "tracked.txt",
            ".gitignore",
            ".gitattributes",
            "excluded.txt",
            "tests/check.txt",
        }
        stream = tar.extractfile("tracked.txt")
        assert stream is not None
        assert stream.read() == b"$Format:%H$\n"
    assert (repo / ".git/index").read_bytes() == before_index
    assert git(repo, "status", "--porcelain") == ""


def test_unborn_head_rejected(tmp_path: Path) -> None:
    git(tmp_path, "init")
    with pytest.raises(WorkspaceError, match="Git command failed"):
        create_archive(tmp_path, tmp_path.parent / "unborn.tar")


@pytest.mark.parametrize("state", ["modified", "untracked", "staged"])
def test_dirty_repository_rejected(repo: Path, tmp_path: Path, state: str) -> None:
    name = "new.txt" if state == "untracked" else "tracked.txt"
    (repo / name).write_text("changed\n")
    if state == "staged":
        git(repo, "add", name)
    with pytest.raises(WorkspaceError, match="clean worktree and index"):
        create_archive(repo, tmp_path / "source.tar")


def test_submodule_rejected(repo: Path, tmp_path: Path) -> None:
    head = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{head},child")
    git(repo, "commit", "-m", "gitlink")
    # The empty directory represents an uninitialized submodule worktree.
    (repo / "child").mkdir()
    with pytest.raises(WorkspaceError, match="submodules"):
        create_archive(repo, tmp_path / "source.tar")


@pytest.mark.parametrize("source", ["nested", "unrelated", "missing"])
def test_invalid_repository_path(repo: Path, tmp_path: Path, source: str) -> None:
    path = repo / "nested" if source == "nested" else tmp_path / source
    if source != "missing":
        path.mkdir()
    with pytest.raises(WorkspaceError):
        create_archive(path, tmp_path / "source.tar")


def test_archive_limit(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_MAX_ARCHIVE_BYTES", 1)
    with pytest.raises(WorkspaceError, match="50 MiB"):
        create_archive(repo, tmp_path / "source.tar")


def test_archive_preserves_blob_bytes_paths_modes_and_symlinks(
    repo: Path, tmp_path: Path
) -> None:
    name = "nested/" + "long" * 40 + "日本語\nfile"
    path = repo / name
    path.parent.mkdir()
    path.write_bytes(b"\x00\xff\r\nraw bytes\n")
    executable = repo / "script.sh"
    executable.write_bytes(b"#!/bin/sh\necho ok\n")
    executable.chmod(0o755)
    (repo / "link").symlink_to(name)
    git(repo, "add", ".")
    git(repo, "commit", "-m", "tree metadata")
    archive = tmp_path / "tree.tar"
    create_archive(repo, archive)
    with tarfile.open(archive) as tar:
        assert tar.getmember("script.sh").mode == 0o755
        assert tar.getmember(name).mode == 0o644
        assert tar.getmember("link").issym()
        assert tar.getmember("link").linkname == name
        content = tar.extractfile(name)
        assert content is not None
        assert content.read() == b"\x00\xff\r\nraw bytes\n"


@pytest.mark.parametrize("mode", ["success", "invalid_utf8", "git_failure", "oversize"])
async def test_collect_diff(mode: str) -> None:
    environment = MagicMock(spec=Environment)
    environment.execute = AsyncMock(
        return_value=CommandResult(1 if mode == "git_failure" else 0, "", "git failed")
    )
    environment.read = AsyncMock(
        return_value=b"\xff" if mode == "invalid_utf8" else b"patch"
    )
    if mode == "oversize":
        environment.read.side_effect = EnvironmentOperationError(
            "guest file exceeds configured read limit"
        )
    if mode == "success":
        assert await collect_diff(environment, Workspace("/different/repo")) == "patch"
        assert environment.execute.await_args_list[0].args == (["git", "add", "-A"],)
        assert all(
            call.kwargs == {"cwd": "/different/repo"}
            for call in environment.execute.await_args_list
        )
        environment.read.assert_awaited_once_with(
            "/tmp/xi-diff.patch", max_bytes=5 * 1024 * 1024
        )
    else:
        with pytest.raises((WorkspaceError, EnvironmentOperationError)):
            await collect_diff(environment, Workspace("/different/repo"))
    if mode == "git_failure":
        environment.read.assert_not_awaited()

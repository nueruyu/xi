import subprocess
import tarfile
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from microsandbox import Network, Sandbox
from xi_core import sandbox as module
from xi_core.sandbox import (
    CommandResult,
    RepositorySandbox,
    WorkspaceError,
    _create_archive,
    _guest_file_path,
    open_repository,
)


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


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init")
    (path / "tracked.txt").write_text("original\n")
    git(path, "add", ".")
    git(path, "commit", "-m", "baseline")
    return path


def test_archive_contains_committed_files_only(repo: Path, tmp_path: Path) -> None:
    (repo / ".gitignore").write_text("ignored.txt\ntracked.txt\n")
    (repo / ".gitattributes").write_text("excluded.txt export-ignore\n")
    (repo / "excluded.txt").write_text("not exported\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "export policy")
    (repo / "ignored.txt").write_text("not transferred\n")
    before_index = (repo / ".git/index").read_bytes()
    archive = tmp_path / "source.tar"
    _create_archive(repo, archive)
    with tarfile.open(archive) as tar:
        assert set(tar.getnames()) == {"tracked.txt", ".gitignore", ".gitattributes"}
        stream = tar.extractfile("tracked.txt")
        assert stream is not None
        assert stream.read() == b"original\n"
    assert (repo / ".git/index").read_bytes() == before_index
    assert git(repo, "status", "--porcelain") == ""


def test_unborn_head_rejected(tmp_path: Path) -> None:
    git(tmp_path, "init")
    with pytest.raises(WorkspaceError, match="Git command failed"):
        _create_archive(tmp_path, tmp_path.parent / "unborn.tar")


@pytest.mark.parametrize("state", ["modified", "untracked", "staged"])
def test_dirty_repository_rejected(repo: Path, tmp_path: Path, state: str) -> None:
    name = "new.txt" if state == "untracked" else "tracked.txt"
    (repo / name).write_text("changed\n")
    if state == "staged":
        git(repo, "add", name)
    with pytest.raises(WorkspaceError, match="clean worktree and index"):
        _create_archive(repo, tmp_path / "source.tar")


def test_submodule_rejected(repo: Path, tmp_path: Path) -> None:
    head = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{head},child")
    git(repo, "commit", "-m", "gitlink")
    # The empty directory represents an uninitialized submodule worktree.
    (repo / "child").mkdir()
    with pytest.raises(WorkspaceError, match="submodules"):
        _create_archive(repo, tmp_path / "source.tar")


@pytest.mark.parametrize("source", ["nested", "unrelated", "missing"])
def test_invalid_repository_path(repo: Path, tmp_path: Path, source: str) -> None:
    path = repo / "nested" if source == "nested" else tmp_path / source
    if source != "missing":
        path.mkdir()
    with pytest.raises(WorkspaceError):
        _create_archive(path, tmp_path / "source.tar")


def test_archive_limit(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_MAX_ARCHIVE_BYTES", 1)
    with pytest.raises(WorkspaceError, match="50 MiB"):
        _create_archive(repo, tmp_path / "source.tar")


@pytest.mark.parametrize(
    "path", ["", ".", "./", "/etc/passwd", "..", "a/../b", "a//b", "a/", "a\x00b"]
)
def test_invalid_guest_paths(path: str) -> None:
    with pytest.raises(ValueError, match="repository-relative"):
        _guest_file_path(path)


def test_guest_path_is_lexical_only() -> None:
    assert _guest_file_path("nested/file.txt") == "/workspace/repo/nested/file.txt"
    # No guest filesystem is consulted: symlink enforcement is future tool work.
    assert _guest_file_path("symlink/file") == "/workspace/repo/symlink/file"


async def test_run_forwards_arguments_and_nonzero_exit() -> None:
    sdk = MagicMock(spec=Sandbox)
    sdk.exec = AsyncMock(
        return_value=SimpleNamespace(exit_code=7, stdout_text="out", stderr_text="err")
    )
    result = await RepositorySandbox(sdk).run(["printf", "a; echo unsafe"], timeout=1.5)
    sdk.exec.assert_awaited_once_with(
        "printf", ["a; echo unsafe"], cwd="/workspace/repo", timeout=1.5
    )
    assert result == CommandResult(7, "out", "err")


@pytest.mark.parametrize(
    "argv,timeout",
    [
        ([], 1.0),
        ([""], 1.0),
        (["x"], 0),
        (["x"], -1),
        (["x"], 601),
        (["x"], float("nan")),
    ],
)
async def test_run_rejects_invalid_parameters(argv: list[str], timeout: float) -> None:
    sdk = MagicMock(spec=Sandbox)
    with pytest.raises(ValueError):
        await RepositorySandbox(sdk).run(argv, timeout=timeout)
    sdk.exec.assert_not_called()


async def test_text_io() -> None:
    sdk = MagicMock(spec=Sandbox)
    sdk.fs.read_text = AsyncMock(return_value="日本語")
    sdk.fs.write = AsyncMock()
    workspace = RepositorySandbox(sdk)
    await workspace.write_text("file.txt", "日本語")
    assert await workspace.read_text("file.txt") == "日本語"
    sdk.fs.write.assert_awaited_once_with("/workspace/repo/file.txt", "日本語".encode())
    sdk.fs.read_text.assert_awaited_once_with("/workspace/repo/file.txt")


@pytest.mark.parametrize("failure", ["none", "body", "setup", "create"])
async def test_context_releases_archive_and_sdk(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    sdk = MagicMock(spec=Sandbox)
    sdk.__aenter__ = AsyncMock(return_value=sdk)
    sdk.__aexit__ = AsyncMock(return_value=False)
    sdk.fs.mkdir = AsyncMock()
    sdk.fs.copy_from_host = AsyncMock()
    sdk.exec = AsyncMock(
        return_value=SimpleNamespace(exit_code=0, stdout_text="", stderr_text="")
    )
    if failure == "setup":
        sdk.exec.return_value.exit_code = 1
    factory = MagicMock()
    factory.create = AsyncMock(return_value=sdk)
    if failure == "create":
        factory.create.side_effect = RuntimeError("creation failed")
    monkeypatch.setattr(module, "Sandbox", factory)
    archives: list[Path] = []
    original = module._create_archive

    def archive(source: Path, target: Path) -> None:
        original(source, target)
        archives.append(target)

    monkeypatch.setattr(module, "_create_archive", archive)

    async def use() -> None:
        async with open_repository(repo):
            assert archives[0].is_file()
            if failure == "body":
                raise RuntimeError("body failed")

    if failure == "none":
        await use()
    else:
        with pytest.raises((RuntimeError, WorkspaceError)):
            await use()
    assert len(archives) == 1
    assert not archives[0].parent.exists()
    if failure != "create":
        sdk.__aexit__.assert_awaited_once()
        sdk.fs.copy_from_host.assert_awaited_once_with(
            str(archives[0]), "/tmp/xi-source.tar"
        )
    kwargs = factory.create.call_args.kwargs
    assert kwargs["network"] == Network.none()
    assert set(kwargs) == {"image", "cpus", "memory", "network"}
    assert factory.create.call_args.args[0].startswith("xi-")


@pytest.mark.parametrize("mode", ["success", "oversize", "invalid_utf8", "git_failure"])
async def test_diff_retrieval(mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    sdk = MagicMock(spec=Sandbox)
    sdk.exec = AsyncMock(
        return_value=SimpleNamespace(
            exit_code=0, stdout_text="", stderr_text="git failed"
        )
    )
    payload = b"patch" if mode != "invalid_utf8" else b"\xff"

    async def chunks() -> AsyncIterator[bytes]:
        yield payload[:1]
        yield payload[1:]

    sdk.fs.read_stream = AsyncMock(return_value=chunks())
    if mode == "oversize":
        monkeypatch.setattr(module, "_MAX_DIFF_BYTES", 2)
    if mode == "git_failure":
        sdk.exec.return_value.exit_code = 1
    if mode == "success":
        assert await RepositorySandbox(sdk).diff() == "patch"
    else:
        match = {
            "oversize": "5 MiB",
            "invalid_utf8": "UTF-8",
            "git_failure": "Guest command exited 1",
        }[mode]
        with pytest.raises(WorkspaceError, match=match):
            await RepositorySandbox(sdk).diff()
    if mode == "git_failure":
        sdk.fs.read_stream.assert_not_awaited()
    else:
        assert sdk.exec.await_args_list[0].args == ("git", ["add", "-A"])

import asyncio
import subprocess
import tarfile
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from microsandbox import (
    ExecEventType,
    ExecHandle,
    ExecTimeoutError,
    MicrosandboxError,
    Network,
    Sandbox,
)
from xi_core import sandbox as module
from xi_core.sandbox import (
    CommandResult,
    RepositorySandbox,
    WorkspaceError,
    _create_archive,
    _guest_file_path,
    open_repository,
)


def command_handle(
    stdout: bytes = b"", stderr: bytes = b"", code: int = 0
) -> MagicMock:
    handle = MagicMock(spec=ExecHandle)

    async def events() -> AsyncIterator[SimpleNamespace]:
        yield SimpleNamespace(event_type=ExecEventType.STDOUT, data=stdout, code=None)
        yield SimpleNamespace(event_type=ExecEventType.STDERR, data=stderr, code=None)
        yield SimpleNamespace(event_type=ExecEventType.EXITED, data=None, code=code)

    handle.__aiter__.side_effect = events
    handle.kill = AsyncMock()
    handle.wait = AsyncMock(return_value=(code, code == 0))
    return handle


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
    _create_archive(repo, archive)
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
    handle = command_handle(b"out", b"err", 7)
    sdk.exec_stream = AsyncMock(return_value=handle)
    result = await RepositorySandbox(sdk).run(["printf", "a; echo unsafe"], timeout=1.5)
    sdk.exec_stream.assert_awaited_once_with(
        "printf", ["a; echo unsafe"], cwd="/workspace/repo"
    )
    handle.kill.assert_not_awaited()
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
    sdk.exec_stream.assert_not_called()


async def test_text_io() -> None:
    sdk = MagicMock(spec=Sandbox)

    async def chunks() -> AsyncIterator[bytes]:
        payload = "日本語".encode()
        yield payload[:1]
        yield payload[1:]

    sdk.fs.read_stream = AsyncMock(return_value=chunks())
    sdk.fs.write = AsyncMock()
    workspace = RepositorySandbox(sdk)
    await workspace.write_text("file.txt", "日本語")
    assert await workspace.read_text("file.txt") == "日本語"
    sdk.fs.write.assert_awaited_once_with("/workspace/repo/file.txt", "日本語".encode())
    sdk.fs.read_stream.assert_awaited_once_with("/workspace/repo/file.txt")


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

    async def start(*_args: object, **_kwargs: object) -> MagicMock:
        return command_handle(code=1 if failure == "setup" else 0)

    sdk.exec_stream = AsyncMock(side_effect=start)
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

    async def start(*_args: object, **_kwargs: object) -> MagicMock:
        return command_handle(code=1 if mode == "git_failure" else 0)

    sdk.exec_stream = AsyncMock(side_effect=start)
    payload = b"patch" if mode != "invalid_utf8" else b"\xff"

    async def chunks() -> AsyncIterator[bytes]:
        yield payload[:1]
        yield payload[1:]

    sdk.fs.read_stream = AsyncMock(return_value=chunks())
    if mode == "oversize":
        monkeypatch.setattr(module, "_MAX_DIFF_BYTES", 2)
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
        assert sdk.exec_stream.await_args_list[0].args == ("git", ["add", "-A"])


def test_archive_preserves_blob_bytes_paths_modes_and_symlinks(
    repo: Path, tmp_path: Path
) -> None:
    name = "nested/" + "long" * 40 + "\nfile"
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
    _create_archive(repo, archive)
    with tarfile.open(archive) as tar:
        assert tar.getmember("script.sh").mode == 0o755
        assert tar.getmember(name).mode == 0o644
        assert tar.getmember("link").issym()
        assert tar.getmember("link").linkname == name
        content = tar.extractfile(name)
        assert content is not None
        assert content.read() == b"\x00\xff\r\nraw bytes\n"


@pytest.mark.parametrize(
    "stdout,stderr",
    [
        (b"x" * (1024 * 1024 + 1), b""),
        (b"", b"x" * (1024 * 1024 + 1)),
        (b"x" * (512 * 1024), b"y" * (512 * 1024 + 1)),
    ],
)
async def test_command_output_limit_kills_and_waits(
    stdout: bytes, stderr: bytes
) -> None:
    sdk = MagicMock(spec=Sandbox)
    handle = command_handle(stdout, stderr)
    sdk.exec_stream = AsyncMock(return_value=handle)
    with pytest.raises(WorkspaceError, match="command output exceeds 1 MiB"):
        await RepositorySandbox(sdk).run(["noisy"])
    handle.kill.assert_awaited_once()
    handle.wait.assert_awaited_once()


async def test_output_exact_limit_and_split_unicode() -> None:
    sdk = MagicMock(spec=Sandbox)
    handle = command_handle(b"a" * (1024 * 1024))
    sdk.exec_stream = AsyncMock(return_value=handle)
    assert len((await RepositorySandbox(sdk).run(["bounded"])).stdout) == 1024 * 1024
    handle.kill.assert_not_awaited()

    async def split() -> AsyncIterator[SimpleNamespace]:
        for chunk in [b"\xe3", b"\x81\x82"]:
            yield SimpleNamespace(event_type=ExecEventType.STDOUT, data=chunk)
        yield SimpleNamespace(event_type=ExecEventType.EXITED, code=0)

    handle.__aiter__.side_effect = split
    assert (await RepositorySandbox(sdk).run(["unicode"])).stdout == "あ"


@pytest.mark.parametrize(
    "mode",
    [
        "timeout",
        "cancel",
        "kill_closed",
        "cleanup_failure",
        "missing_exit",
        "spawn_failure",
    ],
)
async def test_stream_failure_and_cleanup(mode: str) -> None:
    sdk = MagicMock(spec=Sandbox)
    handle = command_handle(b"x" * (1024 * 1024 + 1))
    sdk.exec_stream = AsyncMock(return_value=handle)
    started = asyncio.Event()

    async def pending() -> AsyncIterator[SimpleNamespace]:
        started.set()
        await asyncio.sleep(30)
        yield SimpleNamespace(event_type=ExecEventType.EXITED, code=0)

    async def empty() -> AsyncIterator[SimpleNamespace]:
        if mode == "spawn_failure":
            yield SimpleNamespace(event_type=ExecEventType.FAILED)

    if mode in {"timeout", "cancel"}:
        handle.__aiter__.side_effect = pending
    elif mode in {"missing_exit", "spawn_failure"}:
        handle.__aiter__.side_effect = empty
    elif mode == "kill_closed":
        handle.kill.side_effect = MicrosandboxError("execution_closed")
    elif mode == "cleanup_failure":
        handle.wait.side_effect = MicrosandboxError("transport failed")
    workspace = RepositorySandbox(sdk)
    if mode == "timeout":
        with pytest.raises(ExecTimeoutError):
            await workspace.run(["sleep"], timeout=0.01)
    elif mode == "cancel":
        task = asyncio.create_task(workspace.run(["sleep"]))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        match = {
            "kill_closed": "command output exceeds",
            "cleanup_failure": "could not confirm",
            "missing_exit": "without an exit status",
            "spawn_failure": "failed to start",
        }[mode]
        with pytest.raises(WorkspaceError, match=match):
            await workspace.run(["command"])
    if mode == "spawn_failure":
        handle.kill.assert_not_awaited()
    else:
        handle.kill.assert_awaited_once()
        handle.wait.assert_awaited_once()


@pytest.mark.parametrize("mode", ["oversize", "exact", "invalid_utf8"])
async def test_file_read_limit(mode: str) -> None:
    sdk = MagicMock(spec=Sandbox)
    payload = (
        b"x" * (1024 * 1024 + (mode == "oversize"))
        if mode != "invalid_utf8"
        else b"\xff"
    )
    delivered = 0

    async def chunks() -> AsyncIterator[bytes]:
        nonlocal delivered
        for offset in range(0, len(payload), 65536):
            delivered += 1
            yield payload[offset : offset + 65536]
        if mode == "oversize":
            pytest.fail("should stop consuming after the limit")

    sdk.fs.read_stream = AsyncMock(return_value=chunks())
    workspace = RepositorySandbox(sdk)
    if mode == "exact":
        assert len(await workspace.read_text("file")) == 1024 * 1024
    else:
        with pytest.raises(
            WorkspaceError, match="1 MiB" if mode == "oversize" else "UTF-8"
        ):
            await workspace.read_text("file")
    assert delivered <= 17

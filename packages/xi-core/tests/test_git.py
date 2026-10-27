import asyncio
import io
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


@pytest.mark.parametrize(
    "mode", ["success", "invalid_utf8", "git_failure", "oversize", "write_failure"]
)
async def test_collect_diff(mode: str) -> None:
    environment = MagicMock(spec=Environment)

    async def execute(argv: list[str], *, cwd: str) -> CommandResult:
        assert cwd == "/different/repo"
        if "mkdtemp" in " ".join(argv):
            return CommandResult(0, "/tmp/xi-diff-test123\n", "")
        code = (
            1
            if mode == "git_failure"
            or (mode == "write_failure" and module._CREATE_PATCH in argv)
            else 0
        )
        return CommandResult(code, "", "git failed")

    environment.execute = AsyncMock(side_effect=execute)
    environment.read = AsyncMock(
        return_value=b"\xff" if mode == "invalid_utf8" else b"patch"
    )
    if mode == "oversize":
        environment.read.side_effect = EnvironmentOperationError(
            "guest file exceeds configured read limit"
        )
    workspace = Workspace("/different/repo", "a" * 40)
    if mode == "success":
        assert await collect_diff(environment, workspace) == "patch"
        environment.read.assert_awaited_once_with(
            "/tmp/xi-diff-test123/patch", max_bytes=5 * 1024 * 1024
        )
    else:
        with pytest.raises((WorkspaceError, EnvironmentOperationError)):
            await collect_diff(environment, workspace)
    if mode == "git_failure":
        environment.read.assert_not_awaited()
    else:
        assert module._CLEAN_PATCH in environment.execute.await_args_list[-1].args[0]


@pytest.fixture
def local_environment() -> MagicMock:
    # Only xi's static guest Git/tempfile helpers run here, on a trusted test repo.
    # This does not substitute for VM isolation or arbitrary project execution.
    environment = MagicMock(spec=Environment)

    async def execute(argv: list[str], *, cwd: str) -> CommandResult:
        result = subprocess.run(argv, cwd=cwd, capture_output=True)
        return CommandResult(
            result.returncode, result.stdout.decode(), result.stderr.decode()
        )

    async def read(path: str, *, max_bytes: int) -> bytes:
        data = Path(path).read_bytes()
        if len(data) > max_bytes:
            raise EnvironmentOperationError("read limit")
        return data

    environment.execute = AsyncMock(side_effect=execute)
    environment.read = AsyncMock(side_effect=read)
    return environment


@pytest.mark.parametrize(
    "operation", ["commit", "amend_gc", "switch", "move_pin", "replace", "uncommitted"]
)
async def test_collects_committed_and_uncommitted_changes(
    repo: Path,
    local_environment: MagicMock,
    operation: str,
) -> None:
    (repo / "obsolete.txt").write_text("old\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "baseline")
    baseline = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "update-ref", "refs/xi/baseline", baseline)
    workspace = Workspace(str(repo), baseline)
    (repo / "tracked.txt").write_text("new code\n")
    (repo / "new.txt").write_text("new file\n")
    (repo / "obsolete.txt").unlink()
    git(repo, "add", "-A")
    if operation != "uncommitted":
        if operation == "amend_gc":
            git(repo, "commit", "--amend", "--no-edit")
            git(repo, "reflog", "expire", "--expire=now", "--all")
            git(repo, "gc", "--prune=now")
        else:
            git(repo, "commit", "-m", "task changes")
    if operation == "switch":
        git(repo, "switch", "-c", "task-result")
    if operation == "move_pin":
        git(repo, "update-ref", "refs/xi/baseline", "HEAD")
    if operation == "replace":
        git(repo, "replace", baseline, "HEAD")
    patch = await collect_diff(local_environment, workspace)
    assert "+new code" in patch
    assert "new file mode" in patch and "b/new.txt" in patch
    assert "deleted file mode" in patch and "a/obsolete.txt" in patch
    path = Path(local_environment.read.await_args.args[0])
    assert not path.exists() and not path.parent.exists()


@pytest.mark.parametrize("baseline", [None, "HEAD", "x" * 40, "a" * 39])
async def test_missing_or_invalid_baseline_rejected(baseline: str | None) -> None:
    environment = MagicMock(spec=Environment)
    with pytest.raises(WorkspaceError, match="valid preparation baseline"):
        await collect_diff(environment, Workspace("/repo", baseline))
    environment.execute.assert_not_called()


@pytest.mark.parametrize("kind", ["commit", "blob"])
async def test_missing_baseline_object_rejected(
    repo: Path, local_environment: MagicMock, kind: str
) -> None:
    baseline = git(repo, "rev-parse", "HEAD").strip()
    oid = baseline
    if kind == "blob":
        oid = git(repo, "rev-parse", "HEAD:tracked.txt").strip()
        (repo / "tracked.txt").write_text("changed\n")
    (repo / ".git/objects" / oid[:2] / oid[2:]).unlink()
    with pytest.raises(
        WorkspaceError,
        match="baseline is missing or invalid"
        if kind == "commit"
        else "Guest command exited",
    ):
        await collect_diff(local_environment, Workspace(str(repo), baseline))
    local_environment.read.assert_not_awaited()


async def test_temporary_patch_is_exclusive(
    repo: Path, tmp_path: Path, local_environment: MagicMock
) -> None:
    baseline = git(repo, "rev-parse", "HEAD").strip()
    victim = tmp_path / "victim"
    victim.write_bytes(b"do not overwrite")
    execute = local_environment.execute.side_effect
    paths: list[Path] = []

    async def collision(argv: list[str], *, cwd: str) -> CommandResult:
        if module._CREATE_PATCH in argv:
            path = Path(argv[-1])
            path.symlink_to(victim)
            paths.append(path)
        return await execute(argv, cwd=cwd)

    local_environment.execute.side_effect = collision
    with pytest.raises(WorkspaceError, match="Guest command exited"):
        await collect_diff(local_environment, Workspace(str(repo), baseline))
    assert victim.read_bytes() == b"do not overwrite"
    assert len(paths) == 1 and not paths[0].parent.exists()


async def test_overlapping_diff_reads_use_independent_files(
    repo: Path, local_environment: MagicMock
) -> None:
    baseline = git(repo, "rev-parse", "HEAD").strip()
    (repo / "tracked.txt").write_text("changed\n")
    barrier = asyncio.Barrier(2)
    read = local_environment.read.side_effect
    paths: list[str] = []

    async def overlapping(path: str, *, max_bytes: int) -> bytes:
        paths.append(path)
        async with asyncio.timeout(5):
            await barrier.wait()
            assert all(Path(p).is_file() for p in paths)
            data = await read(path, max_bytes=max_bytes)
            await barrier.wait()
        return data

    local_environment.read.side_effect = overlapping
    workspace = Workspace(str(repo), baseline)
    first, second = await asyncio.gather(
        collect_diff(local_environment, workspace),
        collect_diff(local_environment, workspace),
    )
    assert first == second and "+changed" in first
    assert len(set(paths)) == 2
    assert all(not Path(p).parent.exists() for p in paths)


def test_archive_uses_one_batch_process(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for i in range(100):
        (repo / f"file-{i}").write_bytes(f"blob {i}\n".encode())
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "many blobs")
    start = MagicMock(wraps=subprocess.Popen)
    monkeypatch.setattr(subprocess, "Popen", start)
    create_archive(repo, tmp_path / "source.tar")
    commands = [call.args[0] for call in start.call_args_list]
    assert len([cmd for cmd in commands if "cat-file" in cmd]) == 1
    assert any("--batch" in cmd for cmd in commands)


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
    with pytest.raises(WorkspaceError, match="Git batch blob"):
        module._read_blob(batch, b"oid", 3)
    assert batch.stdin.getvalue() == b"oid\n"


@pytest.mark.parametrize("primary_failure", [False, True])
async def test_diff_cleanup_failure_does_not_hide_primary_error(
    primary_failure: bool,
) -> None:
    environment = MagicMock(spec=Environment)

    async def execute(argv: list[str], *, cwd: str) -> CommandResult:
        if module._CLEAN_PATCH in argv:
            return CommandResult(1, "", "cleanup failed")
        return CommandResult(0, "/tmp/xi-diff-test123\n", "")

    environment.execute = AsyncMock(side_effect=execute)
    environment.read = AsyncMock(return_value=b"patch")
    error = EnvironmentOperationError("original read failure")
    if primary_failure:
        environment.read.side_effect = error
        with pytest.raises(EnvironmentOperationError) as raised:
            await collect_diff(environment, Workspace("/repo", "a" * 40))
        assert raised.value is error
        assert "cleanup failed" in error.__notes__[0]
    else:
        with pytest.raises(WorkspaceError, match="cleanup failed"):
            await collect_diff(environment, Workspace("/repo", "a" * 40))

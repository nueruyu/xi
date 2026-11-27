import asyncio
import io
import subprocess
import tarfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from xi_core import git as module
from xi_core.environment import CommandResult, Environment, EnvironmentOperationError
from xi_core.git import GitError, GitRepository, collect_diff, create_archive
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
    with pytest.raises(GitError, match="Git command failed"):
        create_archive(tmp_path, tmp_path.parent / "unborn.tar")


@pytest.mark.parametrize("state", ["modified", "untracked", "staged"])
def test_dirty_repository_rejected(repo: Path, tmp_path: Path, state: str) -> None:
    name = "new.txt" if state == "untracked" else "tracked.txt"
    (repo / name).write_text("changed\n")
    if state == "staged":
        git(repo, "add", name)
    with pytest.raises(GitError, match="clean worktree and index"):
        create_archive(repo, tmp_path / "source.tar")


def test_submodule_rejected(repo: Path, tmp_path: Path) -> None:
    head = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{head},child")
    git(repo, "commit", "-m", "gitlink")
    # The empty directory represents an uninitialized submodule worktree.
    (repo / "child").mkdir()
    with pytest.raises(GitError, match="submodules"):
        create_archive(repo, tmp_path / "source.tar")


@pytest.mark.parametrize("source", ["nested", "unrelated", "missing"])
def test_invalid_repository_path(repo: Path, tmp_path: Path, source: str) -> None:
    path = repo / "nested" if source == "nested" else tmp_path / source
    if source != "missing":
        path.mkdir()
    with pytest.raises(GitError):
        create_archive(path, tmp_path / "source.tar")


def test_archive_limit(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_MAX_ARCHIVE_BYTES", 1)
    with pytest.raises(GitError, match="50 MiB"):
        create_archive(repo, tmp_path / "source.tar")


def test_archive_preserves_blob_bytes_paths_modes_and_symlinks(
    repo: Path, tmp_path: Path
) -> None:
    name = "nested/" + "long" * 40 + "\u65e5\u672c\u8a9e\nfile"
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


@pytest.mark.parametrize("mode", ["success", "git_failure", "oversize"])
async def test_collect_diff(mode: str) -> None:
    environment = MagicMock(spec=Environment)
    environment.execute = AsyncMock(
        side_effect=[
            CommandResult(0, b"", b""),
            EnvironmentOperationError("output limit")
            if mode == "oversize"
            else CommandResult(
                1 if mode == "git_failure" else 0, b"patch\xff", b"git failed"
            ),
        ]
    )
    repository = GitRepository(Workspace("/different/repo"))
    if mode == "success":
        assert (
            await collect_diff(environment, repository, base_commit="a" * 40)
            == b"patch\xff"
        )
    else:
        with pytest.raises((GitError, EnvironmentOperationError)):
            await collect_diff(environment, repository, base_commit="a" * 40)
    assert environment.execute.await_args.kwargs == {
        "cwd": "/different/repo",
        "max_output_bytes": 5 * 1024 * 1024,
    }
    environment.read.assert_not_called()


@pytest.fixture
def local_environment() -> MagicMock:
    # Only xi's static guest Git/tempfile helpers run here, on a trusted test repo.
    # This does not substitute for VM isolation or arbitrary project execution.
    environment = MagicMock(spec=Environment)

    async def execute(
        argv: list[str], *, cwd: str, max_output_bytes: int = 1024 * 1024
    ) -> CommandResult:
        result = await asyncio.to_thread(
            subprocess.run, argv, cwd=cwd, capture_output=True
        )
        if len(result.stdout) + len(result.stderr) > max_output_bytes:
            raise EnvironmentOperationError("output limit")
        return CommandResult(result.returncode, result.stdout, result.stderr)

    environment.execute = AsyncMock(side_effect=execute)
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
    repository = GitRepository(Workspace(str(repo)))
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
    patch = await collect_diff(local_environment, repository, base_commit=baseline)
    assert b"+new code" in patch
    assert b"new file mode" in patch and b"b/new.txt" in patch
    assert b"deleted file mode" in patch and b"a/obsolete.txt" in patch


@pytest.mark.parametrize("baseline", ["", "HEAD", "x" * 40, "a" * 39])
async def test_missing_or_invalid_base_commit_rejected(baseline: str) -> None:
    environment = MagicMock(spec=Environment)
    with pytest.raises(GitError, match="base commit must be a full commit ID"):
        await collect_diff(
            environment, GitRepository(Workspace("/repo")), base_commit=baseline
        )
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
        GitError,
        match="base commit is missing or invalid"
        if kind == "commit"
        else "Guest command exited",
    ):
        await collect_diff(
            local_environment, GitRepository(Workspace(str(repo))), base_commit=baseline
        )
    local_environment.read.assert_not_awaited()


async def test_diff_preserves_index_and_staged_unstaged_state(
    repo: Path,
    local_environment: MagicMock,
) -> None:
    baseline = git(repo, "rev-parse", "HEAD").strip()
    (repo / "tracked.txt").write_text("staged\n")
    git(repo, "add", "tracked.txt")
    (repo / "tracked.txt").write_bytes(b"unstaged\xff\n")
    (repo / ".gitignore").write_text("ignored.txt\n")
    (repo / "ignored.txt").write_text("tracked despite ignore\n")
    git(repo, "add", "--force", "ignored.txt")
    (repo / "new.txt").write_text("untracked\n")
    before_index = (repo / ".git/index").read_bytes()
    staged = git(repo, "diff", "--cached", "--binary")
    # Snapshot status before byte comparison: status itself may refresh the index.
    status = git(repo, "--no-optional-locks", "status", "--porcelain")
    repository = GitRepository(Workspace(str(repo)))
    first, second = await asyncio.gather(
        collect_diff(local_environment, repository, base_commit=baseline),
        collect_diff(local_environment, repository, base_commit=baseline),
    )
    assert first == second
    assert b"+unstaged\xff" in first and b"+staged" not in first
    assert b"b/new.txt" in first and b"b/ignored.txt" in first
    assert (repo / ".git/index").read_bytes() == before_index
    assert git(repo, "diff", "--cached", "--binary") == staged
    assert git(repo, "--no-optional-locks", "status", "--porcelain") == status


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
    with pytest.raises(GitError, match="Git batch blob"):
        module._read_blob(batch, b"oid", 3)
    assert batch.stdin.getvalue() == b"oid\n"


async def test_diff_needs_no_guest_python_and_cleans_private_index(
    repo: Path,
    tmp_path: Path,
    local_environment: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import shutil

    baseline = git(repo, "rev-parse", "HEAD").strip()
    repository = GitRepository(Workspace(str(repo)))
    (repo / "tracked.txt").write_text("changed\n")
    binaries = tmp_path / "bin"
    binaries.mkdir()
    for command in ["git", "sh", "mktemp", "cp", "rm"]:
        executable = shutil.which(command)
        assert executable is not None
        (binaries / command).symlink_to(executable)
    # Record private directories, then use only the documented guest commands.
    executable = shutil.which("mktemp")
    assert executable is not None
    record = tmp_path / "temporary-paths"
    (binaries / "mktemp").unlink()
    (binaries / "mktemp").write_text(
        f'#!/bin/sh\npath=$({executable} "$@") || exit $?\n'
        f'printf "%s\\n" "$path" >> "{record}"\nprintf "%s\\n" "$path"\n'
    )
    (binaries / "mktemp").chmod(0o755)
    monkeypatch.setenv("PATH", str(binaries))
    assert shutil.which("python3") is None
    first, second = await asyncio.gather(
        collect_diff(local_environment, repository, base_commit=baseline),
        collect_diff(local_environment, repository, base_commit=baseline),
    )
    assert first == second and b"+changed" in first
    assert all(not Path(path).exists() for path in record.read_text().splitlines())
    # Git failure also cleans up, without changing the original index.
    before = (repo / ".git/index").read_bytes()
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "diff.algorithm")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "invalid-algorithm")
    with pytest.raises(GitError, match="Guest command exited"):
        await collect_diff(local_environment, repository, base_commit=baseline)
    assert (repo / ".git/index").read_bytes() == before
    paths = record.read_text().splitlines()
    assert len(paths) == len(set(paths)) == 3
    assert all(not Path(path).exists() for path in paths)


@pytest.mark.parametrize("index_mode", ["split", "missing"])
async def test_diff_with_split_or_missing_index(
    repo: Path,
    local_environment: MagicMock,
    index_mode: str,
) -> None:
    baseline = git(repo, "rev-parse", "HEAD").strip()
    if index_mode == "split":
        git(repo, "config", "core.splitIndex", "true")
        git(repo, "update-index", "--split-index")
    else:
        (repo / ".git/index").unlink()
    (repo / "tracked.txt").write_text("changed\n")
    before = (repo / ".git/index").read_bytes() if index_mode == "split" else None
    patch = await collect_diff(
        local_environment, GitRepository(Workspace(str(repo))), base_commit=baseline
    )
    assert b"+changed" in patch
    if before is None:
        assert not (repo / ".git/index").exists()
    else:
        assert (repo / ".git/index").read_bytes() == before


async def test_repository_has_no_comparison_state_and_accepts_different_bases(
    repo: Path,
    local_environment: MagicMock,
) -> None:
    from dataclasses import fields

    repository = GitRepository(Workspace(str(repo)))
    assert {field.name for field in fields(repository)} == {"workspace"}
    original = git(repo, "rev-parse", "HEAD").strip()
    (repo / "tracked.txt").write_text("intermediate\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "intermediate")
    intermediate = git(repo, "rev-parse", "HEAD").strip()
    (repo / "tracked.txt").write_text("current\n")

    original_patch = await collect_diff(
        local_environment, repository, base_commit=original
    )
    intermediate_patch = await collect_diff(
        local_environment, repository, base_commit=intermediate
    )
    assert b"-original\n" in original_patch
    assert b"-intermediate\n" in intermediate_patch
    assert b"+current\n" in original_patch and b"+current\n" in intermediate_patch

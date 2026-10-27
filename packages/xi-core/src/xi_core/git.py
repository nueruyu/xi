from __future__ import annotations

import io
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from .environment import CommandResult, Environment

if TYPE_CHECKING:
    from .workspace import Workspace

_MAX_ARCHIVE_BYTES = 50 * 1024 * 1024


class WorkspaceError(RuntimeError):
    """A Git repository could not be prepared or its changes collected."""


_CREATE_PATCH = """import os, subprocess, sys
fd = os.open(sys.argv[2], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
with os.fdopen(fd, 'wb') as patch:
    result = subprocess.run(
        ['git', '--no-replace-objects', 'diff', '--cached', '--binary', sys.argv[1], '--'],
        stdout=patch,
    )
sys.exit(result.returncode)
"""
_CLEAN_PATCH = """from pathlib import Path
import sys
path = Path(sys.argv[1])
try:
    path.unlink(missing_ok=True)
finally:
    path.parent.rmdir()
"""


async def collect_diff(environment: Environment, workspace: Workspace) -> str:
    """Return all staged/worktree changes against the trusted preparation baseline."""
    baseline = workspace.baseline_commit
    if (
        baseline is None
        or re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", baseline) is None
    ):
        raise WorkspaceError("workspace has no valid preparation baseline")
    checked = await environment.execute(
        ["git", "--no-replace-objects", "cat-file", "-e", f"{baseline}^{{commit}}"],
        cwd=workspace.path,
    )
    if checked.exit_code:
        raise WorkspaceError(
            "preparation baseline is missing or invalid; refusing diff collection"
        )
    _require_guest_success(
        await environment.execute(["git", "add", "-A"], cwd=workspace.path)
    )
    created = await environment.execute(
        [
            "python3",
            "-c",
            "import tempfile; print(tempfile.mkdtemp(prefix='xi-diff-', dir='/tmp'))",
        ],
        cwd=workspace.path,
    )
    _require_guest_success(created)
    directory = created.stdout.strip()
    if re.fullmatch(r"/tmp/xi-diff-[A-Za-z0-9_-]+", directory) is None:
        raise WorkspaceError("guest returned an invalid diff temporary directory")
    path = f"{directory}/patch"
    error: BaseException | None = None
    try:
        result = await environment.execute(
            ["python3", "-c", _CREATE_PATCH, baseline, path], cwd=workspace.path
        )
        _require_guest_success(result)
        data = await environment.read(path, max_bytes=5 * 1024 * 1024)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError("guest diff is not UTF-8 text") from exc
    except BaseException as exc:
        error = exc
        raise
    finally:
        try:
            _require_guest_success(
                await environment.execute(
                    ["python3", "-c", _CLEAN_PATCH, path], cwd=workspace.path
                )
            )
        except Exception as cleanup_error:
            if error is None:
                raise
            error.add_note(f"diff temporary cleanup failed: {cleanup_error}")


def _require_guest_success(result: CommandResult) -> None:
    if result.exit_code != 0:
        raise WorkspaceError(
            f"Guest command exited {result.exit_code}: {result.stderr.strip()}"
        )


def _git(repo: Path, *arguments: str) -> str:
    return _git_bytes(repo, *arguments).decode("utf-8", errors="surrogateescape")


def _git_bytes(repo: Path, *arguments: str) -> bytes:
    completed = subprocess.run(
        [
            "git",
            "--no-optional-locks",
            "-c",
            "core.fsmonitor=false",
            "-C",
            str(repo),
            *arguments,
        ],
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise WorkspaceError(
            f"Git command failed: {completed.stderr.decode(errors='replace').strip()}"
        )
    return completed.stdout


def create_archive(repo: Path, archive: Path) -> None:
    if not repo.is_dir():
        raise WorkspaceError("repository path does not exist")
    top_level = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).resolve()
    if top_level != repo.resolve():
        raise WorkspaceError("repository path must be the Git repository root")
    head = _git(repo, "rev-parse", "--verify", "HEAD^{commit}").strip()
    if _git(repo, "status", "--porcelain", "--untracked-files=all").strip():
        raise WorkspaceError("repository must have a clean worktree and index")
    if any(
        line.startswith("160000 ")
        for line in _git(repo, "ls-files", "--stage").splitlines()
    ):
        raise WorkspaceError("submodules are not supported yet")
    entries = _git_bytes(repo, "ls-tree", "-rlz", "--full-tree", head)
    with (
        tempfile.TemporaryFile() as errors,
        subprocess.Popen(
            [
                "git",
                "--no-optional-locks",
                "-c",
                "core.fsmonitor=false",
                "-C",
                str(repo),
                "cat-file",
                "--batch",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=errors,
        ) as batch,
        tarfile.open(archive, "w", format=tarfile.GNU_FORMAT) as tar,
    ):
        try:
            for entry in entries.split(b"\0"):
                if not entry:
                    continue
                metadata, name = entry.split(b"\t", 1)
                mode, kind, oid, size = metadata.split()
                if kind != b"blob" or mode not in {b"100644", b"100755", b"120000"}:
                    raise WorkspaceError(
                        "unsupported Git tree entry (including submodules)"
                    )
                if tar.offset + int(size) + 512 > _MAX_ARCHIVE_BYTES:
                    raise WorkspaceError("repository archive exceeds 50 MiB limit")
                content = _read_blob(batch, oid, int(size))
                info = tarfile.TarInfo(name.decode("utf-8", errors="surrogateescape"))
                if mode == b"120000":
                    info.type = tarfile.SYMTYPE
                    info.mode = 0o777
                    info.linkname = content.decode("utf-8", errors="surrogateescape")
                    tar.addfile(info)
                else:
                    info.mode = 0o755 if mode == b"100755" else 0o644
                    info.size = len(content)
                    tar.addfile(info, io.BytesIO(content))
                if tar.offset > _MAX_ARCHIVE_BYTES:
                    raise WorkspaceError("repository archive exceeds 50 MiB limit")
            assert batch.stdin is not None
            batch.stdin.close()
            if batch.wait() != 0:
                errors.seek(0)
                raise WorkspaceError(
                    f"Git batch failed: {errors.read(4096).decode(errors='replace')}"
                )
        except BaseException:
            batch.kill()
            raise
    if archive.stat().st_size > _MAX_ARCHIVE_BYTES:
        raise WorkspaceError("repository archive exceeds 50 MiB limit")


def _read_blob(batch: subprocess.Popen[bytes], oid: bytes, size: int) -> bytes:
    assert batch.stdin is not None and batch.stdout is not None
    batch.stdin.write(oid + b"\n")
    batch.stdin.flush()
    header = batch.stdout.readline(1024).split()
    if header != [oid, b"blob", str(size).encode("ascii")]:
        raise WorkspaceError("invalid Git batch blob header")
    content = batch.stdout.read(size)
    if len(content) != size or batch.stdout.read(1) != b"\n":
        raise WorkspaceError("truncated Git batch blob")
    return content

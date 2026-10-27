from __future__ import annotations

import io
import subprocess
import tarfile
from pathlib import Path
from typing import TYPE_CHECKING

from .environment import CommandResult, Environment

if TYPE_CHECKING:
    from .workspace import Workspace

_MAX_ARCHIVE_BYTES = 50 * 1024 * 1024


class WorkspaceError(RuntimeError):
    """A Git repository could not be prepared or its changes collected."""


async def collect_diff(environment: Environment, workspace: Workspace) -> str:
    """Return a guest Git binary patch; never apply it to the host."""
    _require_guest_success(
        await environment.execute(["git", "add", "-A"], cwd=workspace.path)
    )
    # The fixed script redirects the patch without passing it through stdout's cap.
    result = await environment.execute(
        ["sh", "-c", "git diff --cached --binary HEAD > /tmp/xi-diff.patch"],
        cwd=workspace.path,
    )
    _require_guest_success(result)
    data = await environment.read("/tmp/xi-diff.patch", max_bytes=5 * 1024 * 1024)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise WorkspaceError("guest diff is not UTF-8 text") from exc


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
    with tarfile.open(archive, "w", format=tarfile.GNU_FORMAT) as tar:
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
            content = _git_bytes(repo, "cat-file", "blob", oid.decode("ascii"))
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
    if archive.stat().st_size > _MAX_ARCHIVE_BYTES:
        raise WorkspaceError("repository archive exceeds 50 MiB limit")

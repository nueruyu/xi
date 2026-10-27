from __future__ import annotations

import asyncio
import subprocess
import tempfile
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import uuid4

from microsandbox import Network, Sandbox

_GUEST_REPO = "/workspace/repo"
_MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
_MAX_DIFF_BYTES = 5 * 1024 * 1024


class WorkspaceError(RuntimeError):
    """A repository cannot be prepared or operated on in the sandbox."""


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int
    stdout: str
    stderr: str


class RepositorySandbox:
    """Trusted-caller operations on a guest copy; paths are not symlink-safe."""

    def __init__(self, sandbox: Sandbox) -> None:
        self._sandbox = sandbox

    async def run(
        self,
        argv: Sequence[str],
        *,
        timeout: float = 30.0,
    ) -> CommandResult:
        if not argv or not argv[0]:
            raise ValueError("argv must contain an executable")
        if not 0 < timeout <= 600:
            raise ValueError("timeout must be between 0 and 600 seconds")

        output = await self._sandbox.exec(
            argv[0], list(argv[1:]), cwd=_GUEST_REPO, timeout=timeout
        )
        return CommandResult(
            exit_code=output.exit_code,
            stdout=output.stdout_text,
            stderr=output.stderr_text,
        )

    async def read_text(self, relative_path: str) -> str:
        return await self._sandbox.fs.read_text(_guest_file_path(relative_path))

    async def write_text(self, relative_path: str, content: str) -> None:
        await self._sandbox.fs.write(
            _guest_file_path(relative_path), content.encode("utf-8")
        )

    async def diff(self) -> str:
        # Stage new, changed, and deleted non-ignored files. This changes only the
        # guest repository's index; it does not stage anything on the host.
        _require_success(await self.run(["git", "add", "-A"]))
        # Keep the patch in the guest until bounded retrieval; the shell script
        # is constant and never contains caller-provided paths or arguments.
        result = await self.run(
            ["sh", "-c", "git diff --cached --binary HEAD > /tmp/xi-diff.patch"]
        )
        _require_success(result)
        data = bytearray()
        async for chunk in await self._sandbox.fs.read_stream("/tmp/xi-diff.patch"):
            if len(data) + len(chunk) > _MAX_DIFF_BYTES:
                raise WorkspaceError("guest diff exceeds 5 MiB limit")
            data.extend(chunk)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError("guest diff is not UTF-8 text") from exc


def _require_success(result: CommandResult) -> None:
    if result.exit_code != 0:
        raise WorkspaceError(
            f"Guest command exited {result.exit_code}: {result.stderr.strip()}"
        )


def _guest_file_path(relative_path: str) -> str:
    path = PurePosixPath(relative_path)
    if (
        "\x00" in relative_path
        or not relative_path
        or path.is_absolute()
        or path == PurePosixPath(".")
        or any(part in {"..", ""} for part in relative_path.split("/"))
    ):
        raise ValueError("expected a repository-relative file path")
    return f"{_GUEST_REPO}/{path.as_posix()}"


def _git(repo: Path, *arguments: str) -> str:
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
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise WorkspaceError(f"Git command failed: {completed.stderr.strip()}")
    return completed.stdout


def _create_archive(repo: Path, archive: Path) -> None:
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
    _git(repo, "archive", "--format=tar", f"--output={archive}", head)
    if archive.stat().st_size > _MAX_ARCHIVE_BYTES:
        raise WorkspaceError("repository archive exceeds 50 MiB limit")


@asynccontextmanager
async def open_repository(repo: Path) -> AsyncGenerator[RepositorySandbox]:
    """Copy a clean trusted Git HEAD into a temporary VM, without host mounts.

    Git export attributes apply; history, ignored files, submodule contents, and
    resolved LFS objects are not transferred. No guest changes are applied back.
    """
    with tempfile.TemporaryDirectory(prefix="xi-archive-") as temp_dir:
        archive = Path(temp_dir) / "source.tar"
        # Git work must happen before VM startup; keep host execution constrained
        # to repository-inspection/archive Git commands, never project programs.
        await asyncio.to_thread(_create_archive, repo.resolve(), archive)
        name = f"xi-{uuid4().hex}"
        async with await Sandbox.create(
            name,
            image="python:3.11",
            cpus=2,
            memory=1024,
            network=Network.none(),
        ) as sandbox:
            await sandbox.fs.mkdir("/workspace")
            await sandbox.fs.mkdir(_GUEST_REPO)
            await sandbox.fs.copy_from_host(str(archive), "/tmp/xi-source.tar")
            workspace = RepositorySandbox(sandbox)

            async def setup(*argv: str) -> None:
                _require_success(await workspace.run(argv, timeout=120.0))

            await setup("tar", "-xf", "/tmp/xi-source.tar", "-C", _GUEST_REPO)
            await setup("git", "init")
            await setup("git", "config", "user.name", "xi")
            await setup("git", "config", "user.email", "xi@localhost.invalid")
            # Archived files were tracked even if they match an ignore rule.
            await setup("git", "add", "--force", "-A")
            await setup("git", "commit", "--allow-empty", "-m", "sandbox baseline")
            yield workspace

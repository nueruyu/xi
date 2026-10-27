from __future__ import annotations

import asyncio
import io
import subprocess
import tarfile
import tempfile
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import uuid4

from microsandbox import (
    ExecEventType,
    ExecHandle,
    ExecTimeoutError,
    MicrosandboxError,
    Network,
    Sandbox,
)

_GUEST_REPO = "/workspace/repo"
_MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
_MAX_DIFF_BYTES = 5 * 1024 * 1024
_MAX_OUTPUT_BYTES = 1024 * 1024
_MAX_READ_BYTES = 1024 * 1024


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

        handle = await self._sandbox.exec_stream(
            argv[0], list(argv[1:]), cwd=_GUEST_REPO
        )
        stdout, stderr = bytearray(), bytearray()
        completed = False
        try:
            # SDK stream events expose no timeout flag. Own the deadline here;
            # consuming EXITED before SDK wait() loses its timeout/error check.
            async with asyncio.timeout(timeout):
                async for event in handle:
                    if event.event_type in {ExecEventType.STDOUT, ExecEventType.STDERR}:
                        data = event.data or b""
                        if len(stdout) + len(stderr) + len(data) > _MAX_OUTPUT_BYTES:
                            raise WorkspaceError("command output exceeds 1 MiB limit")
                        target = (
                            stdout
                            if event.event_type == ExecEventType.STDOUT
                            else stderr
                        )
                        target.extend(data)
                    elif (
                        event.event_type == ExecEventType.EXITED
                        and event.code is not None
                    ):
                        completed = True
                        return CommandResult(
                            event.code,
                            stdout.decode("utf-8", errors="replace"),
                            stderr.decode("utf-8", errors="replace"),
                        )
                    elif event.event_type == ExecEventType.FAILED:
                        completed = True
                        raise WorkspaceError("guest command failed to start")
                raise WorkspaceError("command stream ended without an exit status")
        except TimeoutError as exc:
            await _stop_command(handle)
            raise ExecTimeoutError(f"guest command exceeded {timeout} seconds") from exc
        except BaseException:
            if not completed:
                await _stop_command(handle)
            raise

    async def read_text(self, relative_path: str) -> str:
        return await self._read_text(
            _guest_file_path(relative_path),
            _MAX_READ_BYTES,
            "file read exceeds 1 MiB limit",
        )

    async def _read_text(self, path: str, limit: int, error: str) -> str:
        data = bytearray()
        async for chunk in await self._sandbox.fs.read_stream(path):
            if len(data) + len(chunk) > limit:
                raise WorkspaceError(error)
            data.extend(chunk)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError("guest file is not UTF-8 text") from exc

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
        return await self._read_text(
            "/tmp/xi-diff.patch", _MAX_DIFF_BYTES, "guest diff exceeds 5 MiB limit"
        )


async def _stop_command(handle: ExecHandle) -> None:
    try:
        async with asyncio.timeout(5):
            try:
                await handle.kill()
            except MicrosandboxError:
                # A command may have exited before the kill reached it.
                pass
            # SDK wait discards remaining output rather than collecting it.
            await handle.wait()
    except Exception as exc:
        raise WorkspaceError("could not confirm guest command termination") from exc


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


@asynccontextmanager
async def open_repository(repo: Path) -> AsyncGenerator[RepositorySandbox]:
    """Copy a clean trusted Git HEAD into a temporary VM, without host mounts.

    Git blobs, paths, executable bits, and symlinks are preserved without export
    attributes or checkout filters. No history or resolved LFS objects are copied.
    No guest changes are applied back.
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

            await setup("tar", "-xpf", "/tmp/xi-source.tar", "-C", _GUEST_REPO)
            await setup("git", "init")
            await setup("git", "config", "user.name", "xi")
            await setup("git", "config", "user.email", "xi@localhost.invalid")
            # Archived files were tracked even if they match an ignore rule.
            await setup("git", "add", "--force", "-A")
            await setup("git", "commit", "--allow-empty", "-m", "sandbox baseline")
            yield workspace

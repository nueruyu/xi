from __future__ import annotations

import asyncio
import io
import re
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import uuid4

from ._execution import CommandResult, GitExecution
from .exceptions import GitError, OutputLimitExceeded

_MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
_MAX_PATCH_OUTPUT_BYTES = 5 * 1024 * 1024
_MAX_BATCH_HEADER_BYTES = 1024
_REPOSITORY_SETUP_TIMEOUT_SECONDS = 120
_DEFAULT_WORKTREE_PATH = "/workspace/repo"
_BASELINE_REF = "refs/xi/baseline"
# Overall width, filename width, and maximum number of listed files.
_DIFF_STAT_FORMAT = "--stat=80,50,20"


def is_full_object_id(value: str) -> bool:
    """Git emits lowercase hexadecimal SHA-1 or SHA-256 object IDs."""
    return re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value) is not None


@dataclass(frozen=True, slots=True)
class DiffStat:
    """A bounded file and line summary when a patch exceeds the capture limit."""

    text: str


@dataclass(frozen=True, slots=True)
class GitRepository:
    path: str


async def prepare_repository(
    environment: GitExecution, source: Path, *, path: str = _DEFAULT_WORKTREE_PATH
) -> tuple[GitRepository, str]:
    """Place a clean trusted Git HEAD in an existing VM's unused guest path."""
    target = PurePosixPath(path)
    if (
        not target.is_absolute()
        or not target.name
        or ".." in target.parts
        or "\0" in path
    ):
        raise ValueError(
            "repository path must be absolute, non-root, and contain no parent traversal"
        )
    repository = GitRepository(str(target))
    guest_archive = f"/tmp/xi-source-{uuid4().hex}.tar"

    async def setup(*args: str, cwd: str | None = repository.path) -> CommandResult:
        result = await environment.execute(
            args, cwd=cwd, timeout=_REPOSITORY_SETUP_TIMEOUT_SECONDS
        )
        _require_guest_success(result)
        return result

    with tempfile.TemporaryDirectory(prefix="xi-archive-") as directory:
        archive = Path(directory) / "source.tar"
        await asyncio.to_thread(_create_archive, source.resolve(), archive)
        await environment.mkdir(str(target.parent))
        # Unlike recursive SDK mkdir, this atomically refuses an existing target.
        await setup("mkdir", "--", repository.path, cwd=None)
        await environment.copy_from_host(archive, guest_archive)

    await setup("tar", "-xpf", guest_archive, "-C", repository.path)
    await setup("rm", "--", guest_archive)
    await setup("git", "init")
    await setup("git", "config", "user.name", "xi")
    await setup("git", "config", "user.email", "xi@localhost.invalid")
    # Committed files can match ignore rules; the baseline must still track them.
    await setup("git", "add", "--force", "-A")
    await setup("git", "commit", "--allow-empty", "-m", "sandbox baseline")
    baseline = (
        (await setup("git", "rev-parse", "--verify", "HEAD^{commit}"))
        .stdout.strip()
        .decode("ascii", errors="replace")
    )
    if not is_full_object_id(baseline):
        raise GitError("guest returned an invalid baseline commit ID")
    # This ref protects normal amend/rebase + GC; the trusted ID lives outside the VM.
    await setup("git", "update-ref", _BASELINE_REF, baseline)
    return repository, baseline


# Use a private copy of the index: observing changes must preserve staged state.
# Only the comparison ID is passed as data; paths are discovered inside the guest.
_PRIVATE_INDEX = """set -eu
temporary=$(mktemp -d "${TMPDIR:-/tmp}/xi-index-XXXXXXXXXX")
trap 'rm -rf -- "$temporary"' 0
trap 'exit 1' 1 2 15
index=$(git rev-parse --git-path index)
export GIT_INDEX_FILE="$temporary/index"
if [ -f "$index" ]; then
    cp -- "$index" "$GIT_INDEX_FILE"
else
    git --no-replace-objects read-tree HEAD
fi
git -c core.splitIndex=false -c core.fsmonitor=false add -A
"""
_DIFF = (
    _PRIVATE_INDEX
    + 'git --no-replace-objects diff --cached --binary --no-ext-diff --no-textconv "$1" --'
)
_SNAPSHOT = (
    _PRIVATE_INDEX
    + """tree=$(git --no-replace-objects write-tree)
if [ -n "$1" ]; then
    git update-ref "$1" "$tree"
fi
printf '%s\\n' "$tree"
"""
)


async def snapshot_worktree(
    environment: GitExecution, repository: GitRepository, *, pin_ref: str | None = None
) -> str:
    """Capture the worktree and optionally pin the tree across ordinary Git GC."""
    result = await environment.execute(
        ["sh", "-c", _SNAPSHOT, "xi-snapshot", pin_ref or ""],
        cwd=repository.path,
    )
    _require_guest_success(result)
    oid = result.stdout.strip().decode("ascii", errors="replace")
    if not is_full_object_id(oid):
        raise GitError("guest returned an invalid worktree snapshot ID")
    return oid


async def compare_trees(
    environment: GitExecution, repository: GitRepository, before: str, after: str
) -> str | DiffStat:
    for oid in (before, after):
        if not is_full_object_id(oid):
            raise GitError("comparison requires a full Git object ID")
    command = ["git", "--no-replace-objects", "diff", "--no-ext-diff", "--no-textconv"]
    trees = [f"{before}^{{tree}}", f"{after}^{{tree}}", "--"]
    try:
        result = await environment.execute(
            [*command, "--binary", *trees],
            cwd=repository.path,
            max_output_bytes=_MAX_PATCH_OUTPUT_BYTES,
        )
    except OutputLimitExceeded:
        summary = await environment.execute(
            [*command, _DIFF_STAT_FORMAT, *trees],
            cwd=repository.path,
        )
        _require_guest_success(summary)
        return DiffStat(summary.stdout.decode("utf-8", errors="replace").rstrip())
    _require_guest_success(result)
    return result.stdout.decode("utf-8", errors="replace")


async def collect_diff(
    environment: GitExecution, repository: GitRepository, *, base_commit: str
) -> bytes:
    """Observe current file contents against a commit without changing the index."""
    if not is_full_object_id(base_commit):
        raise GitError("base commit must be a full commit ID")
    checked = await environment.execute(
        ["git", "--no-replace-objects", "cat-file", "-e", f"{base_commit}^{{commit}}"],
        cwd=repository.path,
    )
    if checked.exit_code:
        raise GitError("base commit is missing or invalid; refusing diff collection")
    result = await environment.execute(
        ["sh", "-c", _DIFF, "xi-diff", base_commit],
        cwd=repository.path,
        max_output_bytes=_MAX_PATCH_OUTPUT_BYTES,
    )
    _require_guest_success(result)
    return result.stdout


def _require_guest_success(result: CommandResult) -> None:
    if result.exit_code != 0:
        raise GitError(
            f"Guest command exited {result.exit_code}: {result.stderr.decode(errors='replace').strip()}"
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
        raise GitError(
            f"Git command failed: {completed.stderr.decode(errors='replace').strip()}"
        )
    return completed.stdout


def _create_archive(repo: Path, archive: Path) -> None:
    if not repo.is_dir():
        raise GitError("repository path does not exist")
    top_level = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).resolve()
    if top_level != repo.resolve():
        raise GitError("repository path must be the Git repository root")
    head = _git(repo, "rev-parse", "--verify", "HEAD^{commit}").strip()
    if _git(repo, "status", "--porcelain", "--untracked-files=all").strip():
        raise GitError("repository must have a clean worktree and index")
    if any(
        line.startswith("160000 ")
        for line in _git(repo, "ls-files", "--stage").splitlines()
    ):
        raise GitError("submodules are not supported yet")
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
                    raise GitError("unsupported Git tree entry (including submodules)")
                if tar.offset + int(size) + tarfile.BLOCKSIZE > _MAX_ARCHIVE_BYTES:
                    raise GitError("repository archive exceeds 50 MiB limit")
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
                    raise GitError("repository archive exceeds 50 MiB limit")
            assert batch.stdin is not None
            batch.stdin.close()
            if batch.wait() != 0:
                errors.seek(0)
                raise GitError(
                    f"Git batch failed: {errors.read(4096).decode(errors='replace')}"
                )
        except BaseException:
            batch.kill()
            raise
    if archive.stat().st_size > _MAX_ARCHIVE_BYTES:
        raise GitError("repository archive exceeds 50 MiB limit")


def _read_blob(batch: subprocess.Popen[bytes], oid: bytes, size: int) -> bytes:
    assert batch.stdin is not None and batch.stdout is not None
    batch.stdin.write(oid + b"\n")
    batch.stdin.flush()
    header = batch.stdout.readline(_MAX_BATCH_HEADER_BYTES).split()
    if header != [oid, b"blob", str(size).encode("ascii")]:
        raise GitError("invalid Git batch blob header")
    content = batch.stdout.read(size)
    if len(content) != size or batch.stdout.read(1) != b"\n":
        raise GitError("truncated Git batch blob")
    return content

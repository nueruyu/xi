import asyncio
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .environment import CommandResult, Environment
from .git import WorkspaceError as WorkspaceError
from .git import create_archive


@dataclass(frozen=True, slots=True)
class Workspace:
    """A working directory inside an environment, not an isolation boundary."""

    path: str
    baseline_commit: str | None = None


async def prepare_repository(environment: Environment, repo: Path) -> Workspace:
    """Place a clean trusted Git HEAD in an existing VM's unused repository path."""
    workspace = Workspace("/workspace/repo")

    async def setup(*args: str, cwd: str | None = workspace.path) -> CommandResult:
        result = await environment.execute(args, cwd=cwd, timeout=120)
        if result.exit_code:
            raise WorkspaceError(
                f"Guest setup failed ({result.exit_code}): {result.stderr}"
            )
        return result

    with tempfile.TemporaryDirectory(prefix="xi-archive-") as directory:
        archive = Path(directory) / "source.tar"
        await asyncio.to_thread(create_archive, repo.resolve(), archive)
        await environment.mkdir("/workspace")
        # Unlike recursive SDK mkdir, this atomically refuses an existing target.
        await setup("mkdir", "--", workspace.path, cwd=None)
        await environment.copy_from_host(archive, "/tmp/xi-source.tar")

    await setup("tar", "-xpf", "/tmp/xi-source.tar", "-C", workspace.path)
    await setup("rm", "--", "/tmp/xi-source.tar")
    await setup("git", "init")
    await setup("git", "config", "user.name", "xi")
    await setup("git", "config", "user.email", "xi@localhost.invalid")
    # Committed files can match ignore rules; the baseline must still track them.
    await setup("git", "add", "--force", "-A")
    await setup("git", "commit", "--allow-empty", "-m", "sandbox baseline")
    baseline = (
        await setup("git", "rev-parse", "--verify", "HEAD^{commit}")
    ).stdout.strip()
    if re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", baseline) is None:
        raise WorkspaceError("guest returned an invalid baseline commit ID")
    # This ref protects normal amend/rebase + GC; the trusted ID lives outside the VM.
    await setup("git", "update-ref", "refs/xi/baseline", baseline)
    return Workspace(workspace.path, baseline)

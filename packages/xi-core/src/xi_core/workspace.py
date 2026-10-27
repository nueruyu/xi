import asyncio
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .environment import Environment
from .git import WorkspaceError as WorkspaceError
from .git import create_archive


@dataclass(frozen=True, slots=True)
class Workspace:
    """A working directory inside an environment, not an isolation boundary."""

    path: str


async def prepare_repository(environment: Environment, repo: Path) -> Workspace:
    """Place a clean trusted Git HEAD in an existing VM's unused repository path."""
    workspace = Workspace("/workspace/repo")

    async def setup(*args: str, cwd: str | None = workspace.path) -> None:
        result = await environment.execute(args, cwd=cwd, timeout=120)
        if result.exit_code:
            raise WorkspaceError(
                f"Guest setup failed ({result.exit_code}): {result.stderr}"
            )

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
    return workspace

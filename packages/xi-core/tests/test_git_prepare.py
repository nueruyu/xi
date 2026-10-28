import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from xi_core import git as module
from xi_core.environment import CommandResult, Environment
from xi_core.git import GitError, PreparedRepository, create_archive, prepare_repository
from xi_core.workspace import Workspace


@pytest.mark.parametrize(
    "failure",
    ["none", "archive", "transfer", "setup", "existing_target", "invalid_baseline"],
)
async def test_prepare_in_existing_environment(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    environment = MagicMock(spec=Environment)
    environment.mkdir = AsyncMock()
    archives: list[Path] = []
    original = create_archive
    index = (repo / ".git/index").read_bytes()
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True
    ).stdout

    def archive(source: Path, destination: Path) -> None:
        archives.append(destination)
        if failure == "archive":
            raise GitError("archive failed")
        original(source, destination)

    async def transfer(source: Path, destination: str) -> None:
        assert source.is_file()
        assert destination.startswith("/tmp/xi-source-") and destination.endswith(
            ".tar"
        )
        if failure == "transfer":
            raise RuntimeError("transfer failed")

    async def execute(
        argv: list[str] | tuple[str, ...],
        *,
        cwd: str | None = None,
        timeout: float = 30,
    ) -> CommandResult:
        if argv[0] == "mkdir":
            assert cwd is None
            return CommandResult(
                1 if failure == "existing_target" else 0, b"", b"target exists"
            )
        # The host snapshot is no longer retained during guest setup.
        assert not archives[0].parent.exists()
        assert cwd == "/custom/project"
        assert timeout == 120
        output = (
            "a" * 40
            if argv[:2] == ("git", "rev-parse") and failure != "invalid_baseline"
            else ""
        )
        return CommandResult(
            1 if failure == "setup" else 0, output.encode(), b"setup failed"
        )

    environment.execute = AsyncMock(side_effect=execute)
    environment.copy_from_host = AsyncMock(side_effect=transfer)
    monkeypatch.setattr(module, "create_archive", archive)
    if failure == "none":
        assert await prepare_repository(
            environment, repo, path="/custom/project"
        ) == PreparedRepository(Workspace("/custom/project"), "a" * 40)
        commands = [call.args[0] for call in environment.execute.await_args_list]
        assert ("git", "add", "--force", "-A") in commands
        assert ("git", "commit", "--allow-empty", "-m", "sandbox baseline") in commands
        assert any(
            cmd[0] == "rm" and cmd[-1].startswith("/tmp/xi-source-") for cmd in commands
        )
        assert ("git", "update-ref", "refs/xi/baseline", "a" * 40) in commands
    else:
        expected = RuntimeError if failure == "transfer" else GitError
        message = {
            "archive": "archive failed",
            "transfer": "transfer failed",
            "setup": "setup failed",
            "existing_target": "target exists",
            "invalid_baseline": "invalid baseline commit ID",
        }[failure]
        with pytest.raises(expected, match=message):
            await prepare_repository(environment, repo, path="/custom/project")
    assert archives and not archives[0].parent.exists()
    assert (repo / ".git/index").read_bytes() == index
    assert (repo / "tracked.txt").read_bytes() == b"original\n"
    assert (
        subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
        ).stdout
        == head
    )
    assert {call[0] for call in environment.mock_calls} <= {
        "mkdir",
        "execute",
        "copy_from_host",
    }
    if failure in {"archive", "existing_target"}:
        environment.copy_from_host.assert_not_awaited()


@pytest.mark.parametrize("path", ["relative", "/", "//", "/a/../b", "/a\0b"])
async def test_invalid_repository_destination(repo: Path, path: str) -> None:
    environment = MagicMock(spec=Environment)
    with pytest.raises(ValueError, match="repository path"):
        await prepare_repository(environment, repo, path=path)
    environment.execute.assert_not_called()

from collections.abc import Sequence
from pathlib import Path

from xi_git import CommandResult, GitExecution
from xi_git.exceptions import OutputLimitExceeded
from xi_sandbox import Sandbox
from xi_sandbox.exceptions import CommandOutputLimitExceeded


class SandboxGitExecution(GitExecution):
    def __init__(self, sandbox: Sandbox) -> None:
        self._sandbox = sandbox

    async def execute(
        self,
        argv: Sequence[str],
        *,
        cwd: str | None = None,
        timeout: float = GitExecution.DEFAULT_TIMEOUT_SECONDS,
        max_output_bytes: int = GitExecution.DEFAULT_OUTPUT_BYTES,
    ) -> CommandResult:
        try:
            result = await self._sandbox.execute(
                argv, cwd=cwd, timeout=timeout, max_output_bytes=max_output_bytes
            )
        except CommandOutputLimitExceeded as error:
            raise OutputLimitExceeded(str(error)) from error
        return CommandResult(result.exit_code, result.stdout, result.stderr)

    async def mkdir(self, path: str) -> None:
        await self._sandbox.mkdir(path)

    async def copy_from_host(self, source: Path, destination: str) -> None:
        await self._sandbox.copy_from_host(source, destination)

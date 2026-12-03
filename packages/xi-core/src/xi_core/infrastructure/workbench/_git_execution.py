from collections.abc import Sequence
from pathlib import Path

from xi_git.exceptions import OutputLimitExceeded
from xi_git.execution import (
    DEFAULT_GIT_OUTPUT_BYTES,
    DEFAULT_GIT_TIMEOUT_SECONDS,
    CommandResult,
    GitExecution,
)
from xi_sandbox.environment import Environment
from xi_sandbox.exceptions import CommandOutputLimitExceeded


class SandboxGitExecution(GitExecution):
    def __init__(self, environment: Environment) -> None:
        self._environment = environment

    async def execute(
        self,
        argv: Sequence[str],
        *,
        cwd: str | None = None,
        timeout: float = DEFAULT_GIT_TIMEOUT_SECONDS,
        max_output_bytes: int = DEFAULT_GIT_OUTPUT_BYTES,
    ) -> CommandResult:
        try:
            result = await self._environment.execute(
                argv, cwd=cwd, timeout=timeout, max_output_bytes=max_output_bytes
            )
        except CommandOutputLimitExceeded as error:
            raise OutputLimitExceeded(str(error)) from error
        return CommandResult(result.exit_code, result.stdout, result.stderr)

    async def mkdir(self, path: str) -> None:
        await self._environment.mkdir(path)

    async def copy_from_host(self, source: Path, destination: str) -> None:
        await self._environment.copy_from_host(source, destination)

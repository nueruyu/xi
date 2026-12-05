from dataclasses import dataclass

from ._defaults import DEFAULT_COMMAND_TIMEOUT_SECONDS
from ._environment import AsyncOutputChunk, Environment, OutputChunk


@dataclass(frozen=True, slots=True)
class ShellResult:
    exit_code: int
    stdout: str
    stderr: str


class Shell:
    def __init__(
        self,
        environment: Environment,
        cwd: str,
        *,
        timeout: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
        on_output: OutputChunk | None = None,
    ) -> None:
        self._environment = environment
        self._cwd = cwd
        self._timeout = timeout
        self._on_output = on_output

    async def execute(self, command: str) -> ShellResult:
        """Run a shell command in the task workspace and return output and exit code."""
        result = await self._environment.execute(
            ["sh", "-c", command],
            cwd=self._cwd,
            timeout=self._timeout,
            on_output=self._on_output,
        )
        return ShellResult(
            result.exit_code,
            result.stdout.decode("utf-8", errors="replace"),
            result.stderr.decode("utf-8", errors="replace"),
        )

    async def execute_stream(self, command: str, on_output: AsyncOutputChunk) -> int:
        return await self._environment.execute_stream(
            ["sh", "-c", command],
            cwd=self._cwd,
            timeout=self._timeout,
            on_output=on_output,
        )

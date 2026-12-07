from dataclasses import dataclass

from ._defaults import DEFAULT_COMMAND_TIMEOUT_SECONDS
from ._sandbox import Sandbox
from ._process_executor import OutputChunk


@dataclass(frozen=True, slots=True)
class ShellResult:
    exit_code: int
    stdout: str
    stderr: str


class Shell:
    def __init__(
        self,
        sandbox: Sandbox,
        cwd: str,
        *,
        timeout: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
        on_output: OutputChunk | None = None,
    ) -> None:
        self._sandbox = sandbox
        self._cwd = cwd
        self._timeout = timeout
        self._on_output = on_output

    async def execute(self, command: str) -> ShellResult:
        """Run a shell command in the task workspace and return output and exit code."""
        result = await self._sandbox.execute(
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

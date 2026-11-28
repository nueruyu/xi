from dataclasses import dataclass

from .environment import Environment, OutputChunk
from .workspace import Workspace


@dataclass(frozen=True, slots=True)
class ShellResult:
    exit_code: int
    stdout: str
    stderr: str


class Shell:
    def __init__(
        self,
        environment: Environment,
        workspace: Workspace,
        *,
        timeout: float = 30.0,
        on_output: OutputChunk | None = None,
    ) -> None:
        self._environment = environment
        self._workspace = workspace
        self._timeout = timeout
        self._on_output = on_output

    async def execute(self, command: str) -> ShellResult:
        """Run a shell command in the task workspace and return output and exit code."""
        result = await self._environment.execute(
            ["sh", "-c", command],
            cwd=self._workspace.path,
            timeout=self._timeout,
            on_output=self._on_output,
        )
        return ShellResult(
            result.exit_code,
            result.stdout.decode("utf-8", errors="replace"),
            result.stderr.decode("utf-8", errors="replace"),
        )

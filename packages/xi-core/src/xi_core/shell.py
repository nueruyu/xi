from .environment import CommandResult, Environment
from .workspace import Workspace


class Shell:
    def __init__(
        self, environment: Environment, workspace: Workspace, *, timeout: float = 30.0
    ) -> None:
        self._environment = environment
        self._workspace = workspace
        self._timeout = timeout

    async def execute(self, command: str) -> CommandResult:
        """Run a shell command in the task workspace and return output and exit code."""
        return await self._environment.execute(
            ["sh", "-c", command], cwd=self._workspace.path, timeout=self._timeout
        )

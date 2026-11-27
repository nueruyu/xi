from ....domain.run import RunId
from .._open_workspace import CommandOutput, ResolveWorkspace


class ExecuteWorkspaceCommand:
    def __init__(self, workspace: ResolveWorkspace) -> None:
        self._workspace = workspace

    async def execute(
        self, run_id: RunId, command: str, repository: str | None = None
    ) -> CommandOutput:
        return await self._workspace(run_id).execute_command(command, repository)

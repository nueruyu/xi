from ....domain.run import RunId
from .._open_workspace import ResolveWorkspace


class ReadProjectInstructions:
    def __init__(self, workspace: ResolveWorkspace) -> None:
        self._workspace = workspace

    async def execute(
        self, run_id: RunId, repository: str, directory: str = "."
    ) -> str:
        return await self._workspace(run_id).project_instructions(repository, directory)

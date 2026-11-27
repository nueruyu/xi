from ....domain.run import RunId
from .._open_workspace import ResolveWorkspace


class ListWorkspaceFiles:
    def __init__(self, workspace: ResolveWorkspace) -> None:
        self._workspace = workspace

    async def execute(
        self,
        run_id: RunId,
        repository: str,
        pattern: str = "**/*",
        offset: int = 0,
        limit: int = 80,
    ) -> str:
        return await self._workspace(run_id).list_files(
            repository, pattern, offset, limit
        )

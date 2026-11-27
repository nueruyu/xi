from ....domain.run import RunId
from .._open_workspace import ResolveWorkspace


class ApplyWorkspacePatch:
    def __init__(self, workspace: ResolveWorkspace) -> None:
        self._workspace = workspace

    async def execute(self, run_id: RunId, repository: str, patch: str) -> str:
        return await self._workspace(run_id).apply_patch(repository, patch)

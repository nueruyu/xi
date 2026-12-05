from ....domain.run import RunId
from .._repository_files import RepositoryFiles


class ApplyWorkspacePatch:
    def __init__(self, files: RepositoryFiles) -> None:
        self._files = files

    async def execute(self, run_id: RunId, repository: str, patch: str) -> str:
        return await self._files.apply_patch(run_id, repository, patch)

from ....domain.run import RunId
from .._repository_files import RepositoryFiles


class ListWorkspaceFiles:
    def __init__(self, files: RepositoryFiles) -> None:
        self._files = files

    async def execute(
        self,
        run_id: RunId,
        repository: str,
        pattern: str = "**/*",
        offset: int = 0,
        limit: int = 80,
    ) -> str:
        return await self._files.list_files(
            run_id, repository, pattern, offset, limit
        )

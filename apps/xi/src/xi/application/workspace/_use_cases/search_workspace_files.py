from ....domain.run import RunId
from .._repository_files import RepositoryFiles


class SearchWorkspaceFiles:
    def __init__(self, files: RepositoryFiles) -> None:
        self._files = files

    async def execute(
        self,
        run_id: RunId,
        repository: str,
        query: str,
        path: str,
        regex: bool,
        max_matches: int,
    ) -> str:
        return await self._files.search_files(
            run_id, repository, query, path, regex, max_matches
        )

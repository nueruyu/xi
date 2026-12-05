from ....domain.run import RunId
from .._open_workspace import ResolveWorkspace


class SearchWorkspaceFiles:
    def __init__(self, workspace: ResolveWorkspace) -> None:
        self._workspace = workspace

    async def execute(
        self,
        run_id: RunId,
        repository: str,
        query: str,
        path: str,
        regex: bool,
        max_matches: int,
    ) -> str:
        return await self._workspace(run_id).search_files(
            repository, query, path, regex, max_matches
        )

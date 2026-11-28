from ....domain.run import RunId
from .._open_workspace import ResolveWorkspace


class ReadWorkspaceFile:
    def __init__(self, workspace: ResolveWorkspace) -> None:
        self._workspace = workspace

    async def execute(
        self,
        run_id: RunId,
        repository: str,
        path: str,
        start_line: int,
        line_count: int,
    ) -> str:
        return await self._workspace(run_id).read_file(
            repository, path, start_line, line_count
        )

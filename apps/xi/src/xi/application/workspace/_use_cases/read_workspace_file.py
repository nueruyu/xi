from ....domain.run import RunId
from .._repository_files import RepositoryFiles


class ReadWorkspaceFile:
    def __init__(self, files: RepositoryFiles) -> None:
        self._files = files

    async def execute(
        self,
        run_id: RunId,
        repository: str,
        path: str,
        start_line: int,
        line_count: int,
    ) -> str:
        return await self._files.read_file(
            run_id, repository, path, start_line, line_count
        )

from ....domain.run import RunId
from .._repository_files import RepositoryFiles


class ReadProjectInstructions:
    def __init__(self, files: RepositoryFiles) -> None:
        self._files = files

    async def execute(
        self, run_id: RunId, repository: str, directory: str = "."
    ) -> str:
        return await self._files.project_instructions(run_id, repository, directory)

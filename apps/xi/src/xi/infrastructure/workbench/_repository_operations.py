from collections.abc import Callable

from ...application.workspace import (
    RepositoryCommitter,
    RepositoryFiles,
    WorkspaceCommit,
)
from ...domain.run import RunId
from ._workspace import GitWorkspace


class WorkspaceRepositoryOperations(RepositoryFiles, RepositoryCommitter):
    def __init__(self, workspace: Callable[[RunId], GitWorkspace]) -> None:
        self._workspace = workspace

    async def list_files(
        self, run_id: RunId, repository: str, pattern: str, offset: int, limit: int
    ) -> str:
        return await self._workspace(run_id).list_files(
            repository, pattern, offset, limit
        )

    async def project_instructions(
        self, run_id: RunId, repository: str, directory: str
    ) -> str:
        return await self._workspace(run_id).project_instructions(repository, directory)

    async def read_file(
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

    async def search_files(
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

    async def apply_patch(self, run_id: RunId, repository: str, patch: str) -> str:
        return await self._workspace(run_id).apply_patch(repository, patch)

    async def commit_changes(
        self, run_id: RunId, repository: str, message: str
    ) -> WorkspaceCommit:
        return await self._workspace(run_id).commit_changes(repository, message)

from collections.abc import Awaitable, Callable

from ....domain.run import RunId
from ...run import LocalCommit
from .._open_workspace import CommittingWorkspace


class CommitChanges:
    def __init__(
        self,
        workspace: Callable[[RunId], CommittingWorkspace],
        record: Callable[[RunId, LocalCommit], Awaitable[None]],
    ) -> None:
        self._workspace = workspace
        self._record = record

    async def execute(self, run_id: RunId, repository: str, message: str) -> str:
        commit = await self._workspace(run_id).commit_changes(repository, message)
        await self._record(run_id, LocalCommit(commit.repository, commit.sha, message))
        return commit.sha

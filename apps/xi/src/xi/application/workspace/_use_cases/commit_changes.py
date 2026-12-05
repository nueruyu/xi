from collections.abc import Awaitable, Callable

from ....domain.run import RunId
from ...run import LocalCommit
from .._commit import CommitWorkspaceChanges


class CommitChanges:
    def __init__(
        self,
        commit: CommitWorkspaceChanges,
        record: Callable[[RunId, LocalCommit], Awaitable[None]],
    ) -> None:
        self._commit = commit
        self._record = record

    async def execute(self, run_id: RunId, repository: str, message: str) -> str:
        commit = await self._commit(run_id, repository, message)
        await self._record(run_id, LocalCommit(commit.repository, commit.sha, message))
        return commit.sha

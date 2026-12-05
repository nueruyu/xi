from collections.abc import Awaitable, Callable

from ....domain.run import RunId
from ...run import LocalCommit
from .._commit import RepositoryCommitter


class CommitChanges:
    def __init__(
        self,
        committer: RepositoryCommitter,
        record: Callable[[RunId, LocalCommit], Awaitable[None]],
    ) -> None:
        self._committer = committer
        self._record = record

    async def execute(self, run_id: RunId, repository: str, message: str) -> str:
        commit = await self._committer.commit_changes(run_id, repository, message)
        await self._record(run_id, LocalCommit(commit.repository, commit.sha, message))
        return commit.sha

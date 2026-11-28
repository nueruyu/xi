from collections.abc import Callable

from ....domain.run import RunId
from ... import TransactionScope
from ...run import LocalCommit, RecordObservation, RunObservation
from .._open_workspace import CommittingWorkspace


class CommitChanges:
    def __init__(
        self,
        workspace: Callable[[RunId], CommittingWorkspace],
        record: RecordObservation,
        transaction_scope: TransactionScope,
    ) -> None:
        self._workspace = workspace
        self._record = record
        self._transaction_scope = transaction_scope

    async def execute(self, run_id: RunId, repository: str, message: str) -> str:
        commit = await self._workspace(run_id).commit_changes(repository, message)
        async with self._transaction_scope():
            await self._record(
                RunObservation(
                    run_id, LocalCommit(commit.repository, commit.sha, message)
                )
            )
        return commit.sha

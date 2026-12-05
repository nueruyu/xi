from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.run import RunId


@dataclass(frozen=True, slots=True)
class WorkspaceCommit:
    repository: str
    sha: str


class RepositoryCommitter(ABC):
    @abstractmethod
    async def commit_changes(
        self, run_id: RunId, repository: str, message: str
    ) -> WorkspaceCommit: ...

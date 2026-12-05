from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ...domain.run import RunId


@dataclass(frozen=True, slots=True)
class WorkspaceCommit:
    repository: str
    sha: str


CommitWorkspaceChanges = Callable[[RunId, str, str], Awaitable[WorkspaceCommit]]

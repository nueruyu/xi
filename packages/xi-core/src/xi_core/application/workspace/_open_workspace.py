from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

from ...domain.run import RunId


@dataclass(frozen=True, slots=True)
class CommandOutput:
    exit_code: int
    stdout: str
    stderr: str


@dataclass(frozen=True, slots=True)
class WorkspaceCommit:
    repository: str
    sha: str


class OpenWorkspace(ABC):
    @abstractmethod
    async def execute_command(
        self, command: str, repository: str | None
    ) -> CommandOutput: ...

    @abstractmethod
    async def commit_changes(
        self, repository: str, message: str
    ) -> WorkspaceCommit: ...


ResolveWorkspace = Callable[[RunId], OpenWorkspace]

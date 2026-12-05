from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from ...domain.run import RunId
from ...domain.tool_execution import ToolExecutionId
from ...workspace import DiffStat
from ..tool_execution import CapturedOutput, OutputStream

ReportCommandOutput = Callable[[str, str], Awaitable[None]]
ReceiveCommandOutput = Callable[[OutputStream, bytes], Awaitable[None]]
CommandStatus = Literal["exited", "timed_out", "failed"]


@dataclass(frozen=True, slots=True)
class CommandOutput:
    exit_code: int | None
    stdout: str
    stderr: str
    execution_id: ToolExecutionId | None = None
    captured: CapturedOutput | None = None
    status: CommandStatus = "exited"
    error: str | None = None


@dataclass(frozen=True, slots=True)
class WorkspaceCommit:
    repository: str
    sha: str


class OpenWorkspace(ABC):
    @abstractmethod
    async def execute_command(
        self,
        command: str,
        repository: str | None,
        *,
        report_output: ReportCommandOutput | None = None,
    ) -> CommandOutput: ...

    @abstractmethod
    async def stream_command(
        self,
        command: str,
        repository: str | None,
        *,
        receive_output: ReceiveCommandOutput,
        report_output: ReportCommandOutput | None = None,
    ) -> int: ...

    @abstractmethod
    async def list_files(
        self, repository: str, pattern: str, offset: int, limit: int
    ) -> str: ...

    @abstractmethod
    async def project_instructions(self, repository: str, directory: str) -> str: ...

    @abstractmethod
    async def read_file(
        self, repository: str, path: str, start_line: int, line_count: int
    ) -> str: ...

    @abstractmethod
    async def search_files(
        self, repository: str, query: str, path: str, regex: bool, max_matches: int
    ) -> str: ...

    @abstractmethod
    async def apply_patch(self, repository: str, patch: str) -> str: ...


class CommittingWorkspace(ABC):
    @abstractmethod
    async def commit_changes(
        self, repository: str, message: str
    ) -> WorkspaceCommit: ...


ResolveWorkspace = Callable[[RunId], OpenWorkspace]


class WorkspaceChanges(ABC):
    @property
    @abstractmethod
    def baselines(self) -> dict[str, str]: ...

    @abstractmethod
    async def snapshot(self, repository: str, *, run_start: bool) -> str: ...

    @abstractmethod
    async def diff(
        self, repository: str, before: str, after: str
    ) -> str | DiffStat: ...

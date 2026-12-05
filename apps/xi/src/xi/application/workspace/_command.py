from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from ...domain.run import RunId
from ...domain.session import SessionId
from ...domain.tool_execution import ToolExecutionId
from ..tool_execution import OutputStorageResult, OutputStream

ReportCommandOutput = Callable[[str, str], Awaitable[None]]
ReceiveCommandOutput = Callable[[OutputStream, bytes], Awaitable[None]]
CommandStatus = Literal["exited", "timed_out", "failed"]


@dataclass(frozen=True, slots=True)
class CommandResult:
    execution_id: ToolExecutionId
    exit_code: int | None
    storage: OutputStorageResult
    status: CommandStatus = "exited"
    error: str | None = None


class CommandExecutor(ABC):
    @abstractmethod
    async def execute(
        self,
        run_id: RunId,
        session_id: SessionId,
        execution_id: ToolExecutionId,
        command: str,
        repository: str | None,
        *,
        receive_output: ReceiveCommandOutput | None = None,
        report_output: ReportCommandOutput | None = None,
    ) -> CommandResult: ...

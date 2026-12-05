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


ExecuteCommand = Callable[
    [
        RunId,
        SessionId,
        ToolExecutionId,
        str,
        str | None,
        ReceiveCommandOutput | None,
        ReportCommandOutput | None,
    ],
    Awaitable[CommandResult],
]

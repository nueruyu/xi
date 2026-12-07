from dataclasses import dataclass
from typing import Literal

ToolExecutionOutcome = Literal["completed", "failed", "cancelled", "interrupted"]


ToolExecutionState = Literal["queued", "running"] | ToolExecutionOutcome


@dataclass(frozen=True, slots=True)
class ToolExecutionId:
    value: str


@dataclass(frozen=True, slots=True)
class ToolCallReference:
    call_id: str
    name: str
    execution_id: ToolExecutionId


@dataclass(frozen=True, slots=True)
class ProcessOutput:
    stdout: str | None = None
    stderr: str | None = None

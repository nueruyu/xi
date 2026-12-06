from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Literal

from ..exceptions import ConflictError

ToolExecutionOutcome = Literal["completed", "failed", "cancelled", "interrupted"]


class ToolConcurrency(StrEnum):
    INDEPENDENT = "independent"
    EXCLUSIVE_WORKSPACE = "exclusive_workspace"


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


@dataclass(frozen=True, slots=True)
class ToolExecution:
    id: ToolExecutionId
    name: str
    concurrency: ToolConcurrency
    state: ToolExecutionState = "queued"
    preview: ProcessOutput | None = None

    @property
    def pending(self) -> bool:
        return self.state in {"queued", "running"}

    def start(self) -> "ToolExecution":
        if self.state != "queued":
            raise ConflictError("Only a queued tool execution can start.")
        return replace(self, state="running")

    def report_progress(self, preview: ProcessOutput) -> "ToolExecution":
        if self.state != "running":
            raise ConflictError("Only a running tool can report progress.")
        return replace(self, preview=preview)

    def finish(self, outcome: ToolExecutionOutcome) -> "ToolExecution":
        if not self.pending:
            raise ConflictError("This tool execution already finished.")
        if self.state == "queued" and outcome == "completed":
            raise ConflictError(
                "A tool must start before it can complete successfully."
            )
        return replace(self, state=outcome, preview=None)

from dataclasses import dataclass, replace
from typing import Literal

from .._ids import RunId
from ..exceptions import ConflictError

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


@dataclass(frozen=True, slots=True)
class ToolExecutionSummary:
    content: str
    original_bytes: int
    summary_bytes: int
    metadata: dict[str, object]

    def __post_init__(self) -> None:
        if (
            not self.content.strip()
            or not 0 < self.summary_bytes < self.original_bytes
        ):
            raise ConflictError("A tool execution summary must reduce its context.")


@dataclass(frozen=True, slots=True)
class ToolExecution:
    id: ToolExecutionId
    run_id: RunId
    call_id: str
    name: str
    arguments: str | None
    state: ToolExecutionState = "queued"
    result: str | None = None
    summary: ToolExecutionSummary | None = None

    @property
    def pending(self) -> bool:
        return self.state in {"queued", "running"}

    def start(self) -> "ToolExecution":
        if self.state != "queued":
            raise ConflictError("Only a queued execution can start.")
        return replace(self, state="running")

    def finish(self, outcome: ToolExecutionOutcome, result: str) -> "ToolExecution":
        if not self.pending:
            raise ConflictError("This tool execution already finished.")
        return replace(self, state=outcome, result=result)

    def summarize(self, summary: ToolExecutionSummary) -> "ToolExecution":
        if self.pending or self.summary is not None:
            raise ConflictError("Only an unsummarized, finished execution can be summarized.")
        return replace(self, summary=summary)

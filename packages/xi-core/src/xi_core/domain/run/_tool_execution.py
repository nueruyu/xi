from dataclasses import dataclass, replace
from typing import Literal

from .._ids import RunId
from ..exceptions import ConflictError

ToolExecutionOutcome = Literal["completed", "failed", "cancelled"]
ToolExecutionState = Literal["queued", "running"] | ToolExecutionOutcome


@dataclass(frozen=True, slots=True)
class ToolExecutionId:
    run_id: RunId
    call_id: str


@dataclass(frozen=True, slots=True)
class ToolExecution:
    id: ToolExecutionId
    name: str
    state: ToolExecutionState = "queued"

    @property
    def pending(self) -> bool:
        return self.state in {"queued", "running"}

    def start(self) -> "ToolExecution":
        if self.state != "queued":
            raise ConflictError("Only a queued tool execution can start.")
        return replace(self, state="running")

    def finish(self, outcome: ToolExecutionOutcome) -> "ToolExecution":
        if not self.pending:
            raise ConflictError("This tool execution already finished.")
        if self.state == "queued" and outcome == "completed":
            raise ConflictError(
                "A tool must start before it can complete successfully."
            )
        return replace(self, state=outcome)

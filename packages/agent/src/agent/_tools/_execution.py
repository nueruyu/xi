from dataclasses import dataclass, replace
from typing import Literal

from ..exceptions import ToolError

ToolExecutionOutcome = Literal["completed", "failed", "cancelled"]
ToolExecutionState = Literal["queued", "running"] | ToolExecutionOutcome


@dataclass(frozen=True, slots=True)
class ToolExecution:
    id: str
    call_id: str
    name: str
    arguments: object
    control: bool = False
    state: ToolExecutionState = "queued"
    progress: dict[str, object] | None = None

    @property
    def pending(self) -> bool:
        return self.state in {"queued", "running"}

    def start(self) -> "ToolExecution":
        if self.state != "queued":
            raise ToolError("Only a queued tool can start.")
        return replace(self, state="running")

    def report_progress(self, data: dict[str, object]) -> "ToolExecution":
        if self.state != "running":
            raise ToolError("Only a running tool can report progress.")
        return replace(self, progress=data.copy())

    def finish(self, outcome: ToolExecutionOutcome) -> "ToolExecution":
        if not self.pending:
            raise ToolError("This tool execution already finished.")
        if self.state == "queued" and outcome == "completed":
            raise ToolError("A tool must start before completing.")
        return replace(self, state=outcome, progress=None)

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Literal

from .._ids import RunId
from ..exceptions import ConflictError

ToolExecutionOutcome = Literal["completed", "failed", "cancelled", "interrupted"]


class ToolAccess(StrEnum):
    INDEPENDENT = "independent"
    EXCLUSIVE_WORKSPACE = "exclusive_workspace"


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
    access: ToolAccess = ToolAccess.INDEPENDENT
    preview: dict[str, str] | None = None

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
        return replace(self, state=outcome, preview=None)

    def report(self, preview: dict[str, str]) -> "ToolExecution":
        if self.state != "running":
            raise ConflictError("Only a running tool can report progress.")
        return replace(self, preview=dict(preview))


@dataclass(frozen=True, slots=True)
class ToolSettlement:
    id: ToolExecutionId
    name: str
    outcome: ToolExecutionOutcome
    detail: str

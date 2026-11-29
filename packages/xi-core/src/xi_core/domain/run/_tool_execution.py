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


PENDING_TOOL_STATES: tuple[ToolExecutionState, ...] = ("queued", "running")


def is_tool_pending(state: ToolExecutionState) -> bool:
    return state in PENDING_TOOL_STATES


@dataclass(frozen=True, slots=True)
class ToolExecutionId:
    run_id: RunId
    call_id: str


@dataclass(frozen=True, slots=True)
class ToolExecution:
    id: ToolExecutionId
    name: str
    access: ToolAccess
    state: ToolExecutionState = "queued"

    @property
    def pending(self) -> bool:
        return is_tool_pending(self.state)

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


@dataclass(frozen=True, slots=True)
class ToolSettlement:
    id: ToolExecutionId
    name: str
    outcome: ToolExecutionOutcome
    detail: str

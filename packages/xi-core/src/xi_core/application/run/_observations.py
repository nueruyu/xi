from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ...domain.run import RunId, ToolSettlement
from ._usage import ModelUsage


@dataclass(frozen=True, slots=True)
class WorkspacePreparation:
    ready: bool


@dataclass(frozen=True, slots=True)
class AgentText:
    text: str


@dataclass(frozen=True, slots=True)
class ToolCall:
    name: str
    arguments: str
    call_id: str | None = None


@dataclass(frozen=True, slots=True)
class ToolOutput:
    name: str
    output: str
    call_id: str | None = None


@dataclass(frozen=True, slots=True)
class ToolProgress:
    name: str
    call_id: str
    detail: str


@dataclass(frozen=True, slots=True)
class ApprovalRequested:
    pass


@dataclass(frozen=True, slots=True)
class ToolError:
    name: str
    message: str
    call_id: str | None = None


@dataclass(frozen=True, slots=True)
class LocalCommit:
    repository: str
    commit: str
    message: str


@dataclass(frozen=True, slots=True)
class WorkspaceDiff:
    repository: str
    patch: str


@dataclass(frozen=True, slots=True)
class RunDiff:
    repository: str
    # None reuses the cumulative patch recorded for this repository and run.
    patch: str | None


@dataclass(frozen=True, slots=True)
class DiffSummary:
    repository: str
    stat: str
    run_only: bool = False


@dataclass(frozen=True, slots=True)
class DiffUnavailable:
    repository: str
    reason: str
    run_only: bool = False


ExecutionObservation = (
    WorkspacePreparation
    | AgentText
    | ToolCall
    | ToolOutput
    | ToolProgress
    | ApprovalRequested
    | ToolError
    | LocalCommit
    | WorkspaceDiff
    | RunDiff
    | DiffSummary
    | DiffUnavailable
    | ModelUsage
)
Observe = Callable[[ExecutionObservation], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class RunObservation:
    run_id: RunId
    observed: ExecutionObservation


RecordObservation = Callable[[RunObservation], Awaitable[None]]


async def record_settlements(
    record: RecordObservation, settlements: tuple[ToolSettlement, ...]
) -> None:
    for settlement in settlements:
        tool = settlement.execution
        terminal = ToolOutput if tool.state == "completed" else ToolError
        await record(
            RunObservation(
                tool.id.run_id, terminal(tool.name, settlement.detail, tool.id.call_id)
            )
        )

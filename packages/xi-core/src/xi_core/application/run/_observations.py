from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from ...domain.run import RunId, ToolSettlement
from ._usage import ModelUsage
from ._view import ToolOutputPreview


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
    call_id: str


@dataclass(frozen=True, slots=True)
class ToolStarted:
    name: str
    call_id: str


@dataclass(frozen=True, slots=True)
class ToolProgress:
    name: str
    call_id: str
    preview: ToolOutputPreview


@dataclass(frozen=True, slots=True)
class ApprovalRequested:
    pass


@dataclass(frozen=True, slots=True)
class ModelToolResponse:
    """A model exchange that did not create an execution (e.g. wait or rejected arguments)."""

    name: str
    call_id: str
    arguments: str
    outcome: Literal["success", "failed"]
    detail: str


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


WorkspaceObservation = (
    WorkspacePreparation | WorkspaceDiff | RunDiff | DiffSummary | DiffUnavailable
)

ExecutionObservation = (
    WorkspaceObservation
    | AgentText
    | ToolCall
    | ToolStarted
    | ToolSettlement
    | ToolProgress
    | ApprovalRequested
    | ModelToolResponse
    | LocalCommit
    | ModelUsage
)


@dataclass(frozen=True, slots=True)
class RunObservation:
    run_id: RunId
    observed: ExecutionObservation


RecordObservation = Callable[[RunObservation], Awaitable[None]]


async def record_settlements(
    record: RecordObservation, settlements: tuple[ToolSettlement, ...]
) -> None:
    for settlement in settlements:
        await record(RunObservation(settlement.id.run_id, settlement))

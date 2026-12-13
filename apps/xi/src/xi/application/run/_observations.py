from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from ...domain.run import OutputId, RunId
from ...domain.tool_execution import (
    ProcessOutput,
    ToolExecutionId,
    ToolExecutionOutcome,
    ToolExecutionSummary,
)
from ._metrics import AgentMetrics
from ._usage import InferenceUsageRecord


@dataclass(frozen=True, slots=True)
class AgentText:
    text: str
    output_id: OutputId | None = None


@dataclass(frozen=True, slots=True)
class AgentReasoning:
    text: str


@dataclass(frozen=True, slots=True)
class AgentInference:
    state: Literal["started", "completed", "failed", "cancelled"]


@dataclass(frozen=True, slots=True)
class ToolCall:
    name: str
    arguments: str
    call_id: str
    execution_id: ToolExecutionId


@dataclass(frozen=True, slots=True)
class ToolFinished:
    call_id: str
    name: str
    outcome: ToolExecutionOutcome
    detail: str
    execution_id: ToolExecutionId | None = None


@dataclass(frozen=True, slots=True)
class ToolExecutionSummarized:
    execution_id: ToolExecutionId
    call_id: str
    name: str
    summary: ToolExecutionSummary


@dataclass(frozen=True, slots=True)
class ToolStarted:
    name: str
    call_id: str
    execution_id: ToolExecutionId | None = None


@dataclass(frozen=True, slots=True)
class ToolProgress:
    name: str
    call_id: str
    preview: ProcessOutput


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


WorkspaceObservation = WorkspaceDiff | RunDiff | DiffSummary | DiffUnavailable

ExecutionObservation = (
    WorkspaceObservation
    | AgentText
    | AgentReasoning
    | AgentInference
    | ToolCall
    | ToolStarted
    | ToolFinished
    | ToolExecutionSummarized
    | ToolProgress
    | ApprovalRequested
    | ModelToolResponse
    | LocalCommit
    | InferenceUsageRecord
    | AgentMetrics
)


@dataclass(frozen=True, slots=True)
class RunObservation:
    run_id: RunId
    observed: ExecutionObservation

    @property
    def records_session_activity(self) -> bool:
        return not isinstance(
            self.observed, (InferenceUsageRecord, AgentMetrics, ToolExecutionSummarized)
        )


RecordObservation = Callable[[RunObservation], Awaitable[None]]

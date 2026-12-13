from dataclasses import dataclass
from typing import Literal

from ._metrics import AgentMetrics
from ._usage import ModelUsage


@dataclass(frozen=True, slots=True)
class TextGenerated:
    text: str
    output_id: str | None = None


@dataclass(frozen=True, slots=True)
class ReasoningGenerated:
    text: str


@dataclass(frozen=True, slots=True)
class ModelRequestActivity:
    state: Literal["started", "completed", "failed", "cancelled"]


@dataclass(frozen=True, slots=True)
class UserPromptDelivered:
    prompt_id: str


@dataclass(frozen=True, slots=True)
class ToolCallRejected:
    call_id: str
    name: str
    arguments: object
    reason: str


@dataclass(frozen=True, slots=True)
class ToolExecutionQueued:
    execution_id: str
    call_id: str
    name: str
    arguments: object


@dataclass(frozen=True, slots=True)
class ToolExecutionStarted:
    execution_id: str
    call_id: str
    name: str


@dataclass(frozen=True, slots=True)
class ToolExecutionProgress:
    execution_id: str
    call_id: str
    name: str
    data: dict[str, object]


@dataclass(frozen=True, slots=True)
class ToolExecutionFinished:
    execution_id: str
    call_id: str
    name: str
    outcome: Literal["completed", "failed", "cancelled"]
    result: object


@dataclass(frozen=True, slots=True)
class ToolExecutionSummarized:
    execution_id: str
    call_id: str
    name: str
    content: str
    original_bytes: int
    summary_bytes: int
    metadata: dict[str, object]


AgentEvent = (
    TextGenerated
    | ReasoningGenerated
    | ModelRequestActivity
    | UserPromptDelivered
    | ToolCallRejected
    | ToolExecutionQueued
    | ToolExecutionStarted
    | ToolExecutionProgress
    | ToolExecutionFinished
    | ToolExecutionSummarized
    | ModelUsage
    | AgentMetrics
)

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal


@dataclass(frozen=True, slots=True)
class TextGenerated:
    text: str


@dataclass(frozen=True, slots=True)
class ReasoningGenerated:
    text: str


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
class AgentUsage:
    requests: int
    tool_calls: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    reasoning_tokens: int
    cost_usd: Decimal | None
    unmeasured_requests: int = 0
    peak_context_window_used: float | None = None
    history_tokens_estimate: int | None = None
    cost_incomplete: bool = False
    usage_incomplete: bool = False


AgentEvent = (
    TextGenerated
    | ReasoningGenerated
    | UserPromptDelivered
    | ToolCallRejected
    | ToolExecutionQueued
    | ToolExecutionStarted
    | ToolExecutionProgress
    | ToolExecutionFinished
    | AgentUsage
)

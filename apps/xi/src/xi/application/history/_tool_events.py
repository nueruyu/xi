from collections.abc import Mapping
from types import MappingProxyType

from ...domain.tool_execution import ToolExecutionState

_TOOL_EVENT_KINDS: dict[ToolExecutionState, str] = {
    "queued": "tool_call",
    "running": "tool_started",
    "completed": "tool_result",
    "failed": "tool_error",
    "cancelled": "tool_cancelled",
    "interrupted": "tool_interrupted",
}
TOOL_EVENT_STATES: Mapping[str, ToolExecutionState] = MappingProxyType(
    {kind: state for state, kind in _TOOL_EVENT_KINDS.items()}
)


def tool_event_kind(state: ToolExecutionState) -> str:
    return _TOOL_EVENT_KINDS[state]

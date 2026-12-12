from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class AgentRequest:
    run_id: str
    conversation_id: str
    prompt: str
    instructions: str = ""
    context: str = ""
    tool_summary_metadata_fields: Mapping[str, tuple[str, ...]] = field(
        default_factory=dict[str, tuple[str, ...]]
    )

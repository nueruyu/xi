from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from .events import AgentEvent


@dataclass(frozen=True, slots=True)
class GenerationPreview:
    run_id: str
    text: str
    tool_name: str | None = None
    kind: Literal["text", "reasoning", "tool"] = "text"
    output_id: str | None = None


class AgentObserver(ABC):
    @abstractmethod
    async def on_event(self, event: AgentEvent) -> None:
        """Record the event before returning.

        Acceptance and start must succeed before a tool can act. Raise
        CancelledError before recording either if the run is stopping.
        Failure to record a terminal outcome requires recovery, not replay.
        Tool progress is best-effort; ordinary notification errors are logged.
        Other committed event errors propagate to the caller.
        """
        ...

    def on_final_text(self, output_ids: tuple[str, ...]) -> None:
        """Identify the streamed outputs selected as the returned text."""
        ...

    def on_preview(self, preview: GenerationPreview | None) -> None:
        """Receive a transient preview. Notification errors are logged."""
        ...

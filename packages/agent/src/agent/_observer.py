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


class AgentObserver(ABC):
    @abstractmethod
    async def on_event(self, event: AgentEvent) -> None: ...

    @abstractmethod
    def on_preview(self, preview: GenerationPreview | None) -> None: ...

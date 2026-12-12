from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal

from ...domain.run import ModelProfile, RunId
from ...domain.session import SessionId


@dataclass(frozen=True, slots=True)
class CodingAgentRequest:
    run_id: RunId
    session_id: SessionId
    instruction: str
    repositories: tuple[str, ...]
    context: str = ""
    model_profile: ModelProfile = field(kw_only=True)


@dataclass(frozen=True, slots=True)
class GenerationPreview:
    run_id: str
    text: str
    tool_name: str | None = None
    kind: Literal["text", "reasoning", "tool"] = "text"
    output_id: str | None = None


class CodingAgent(ABC):
    @abstractmethod
    async def run(self, request: CodingAgentRequest) -> None: ...

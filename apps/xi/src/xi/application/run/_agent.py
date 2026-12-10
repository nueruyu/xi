from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from ...domain.run import OutputId, RunId
from ...domain.session import SessionId


@dataclass(frozen=True, slots=True)
class CodingAgentRequest:
    run_id: RunId
    session_id: SessionId
    instruction: str
    repositories: tuple[str, ...]
    context: str = ""


@dataclass(frozen=True, slots=True)
class GenerationPreview:
    run_id: str
    text: str
    tool_name: str | None = None
    kind: Literal["text", "reasoning", "tool"] = "text"
    output_id: str | None = None


@dataclass(frozen=True, slots=True)
class CodingAgentResult:
    text: str
    output_ids: tuple[OutputId, ...] = ()


class CodingAgent(ABC):
    @abstractmethod
    async def run(self, request: CodingAgentRequest) -> CodingAgentResult: ...

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from agent_context import Context

from ...domain.run import RunId
from ...domain.session import SessionId


@dataclass(frozen=True, slots=True)
class InferenceRequest:
    run_id: RunId
    session_id: SessionId
    instruction: str
    repositories: tuple[str, ...]
    context: Context = Context()


@dataclass(frozen=True, slots=True)
class GenerationPreview:
    run_id: str
    text: str
    tool_name: str | None = None
    kind: Literal["text", "reasoning", "tool"] = "text"


class CodingAgent(ABC):
    @abstractmethod
    async def infer(self, request: InferenceRequest) -> str: ...

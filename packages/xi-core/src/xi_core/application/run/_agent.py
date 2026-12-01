from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.environment_policy import WebResearchPolicy
from ...domain.run import RunId
from ...domain.session import SessionId


@dataclass(frozen=True, slots=True)
class InferenceRequest:
    run_id: RunId
    session_id: SessionId
    instruction: str
    repositories: tuple[str, ...]
    previous_runs: tuple[RunId, ...] = ()
    web_research: WebResearchPolicy = WebResearchPolicy("disabled")


@dataclass(frozen=True, slots=True)
class GenerationPreview:
    run_id: str
    text: str
    tool_name: str | None = None


class CodingAgent(ABC):
    def generation_preview(self, session_id: SessionId) -> GenerationPreview | None:
        return None

    @abstractmethod
    async def infer(self, request: InferenceRequest) -> str: ...

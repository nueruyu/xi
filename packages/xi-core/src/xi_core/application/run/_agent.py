from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.run import RunId
from ...domain.session import SessionId


@dataclass(frozen=True, slots=True)
class InferenceRequest:
    run_id: RunId
    session_id: SessionId
    instruction: str
    repositories: tuple[str, ...]
    previous_runs: tuple[RunId, ...] = ()
    https_hosts: tuple[str, ...] = ()


class CodingAgent(ABC):
    @abstractmethod
    async def infer(self, request: InferenceRequest) -> str: ...

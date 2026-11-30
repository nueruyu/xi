from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.run import RunId
from ...domain.session import SessionId
from ._tool_execution_service import ToolExecutionService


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
    async def infer(
        self, request: InferenceRequest, executions: ToolExecutionService
    ) -> str: ...

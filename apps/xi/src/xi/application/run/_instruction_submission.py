from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

from ...domain.run import InstructionId, RunId
from ...domain.session import SessionId


@dataclass(frozen=True, slots=True)
class SubmittedInstruction:
    run_id: RunId
    instruction_id: InstructionId


class InstructionSubmissions(ABC):
    @abstractmethod
    async def find(
        self, session_id: SessionId, submission_id: UUID
    ) -> SubmittedInstruction | None: ...

    @abstractmethod
    async def record(
        self,
        session_id: SessionId,
        submission_id: UUID,
        submitted: SubmittedInstruction,
    ) -> None: ...

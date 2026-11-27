from dataclasses import dataclass, replace
from typing import Literal

from ..exceptions import ConflictError
from ._ids import InstructionId, RunId, SessionId
from ._instruction import Instruction

Publication = Literal["none", "push", "pull_request"]
ExecutionResult = Literal["completed", "failed", "interrupted"]
RunStatus = Literal[
    "queued", "running", "stopping", "stopped", "completed", "failed", "interrupted"
]


@dataclass(frozen=True, slots=True)
class RunInput:
    """Delivery state of an instruction assigned to this running agent."""

    instruction: Instruction
    delivered: bool = False


@dataclass(frozen=True, slots=True)
class Run:
    id: RunId
    session_id: SessionId
    initial_instruction: Instruction
    publication: Publication
    status: RunStatus
    created_at: str
    live_inputs: tuple[RunInput, ...] = ()

    @classmethod
    def queue(
        cls,
        run_id: RunId,
        session_id: SessionId,
        instruction: Instruction,
        publication: Publication,
    ) -> "Run":
        return cls(
            run_id,
            session_id,
            instruction,
            publication,
            "queued",
            instruction.created_at,
        )

    @property
    def can_push(self) -> bool:
        return self.publication in {"push", "pull_request"}

    @property
    def can_open_pull_request(self) -> bool:
        return self.publication == "pull_request"

    @property
    def stop_requested(self) -> bool:
        return self.status == "stopping"

    def start(self) -> "Run":
        if self.status != "queued":
            raise ConflictError("Only a queued run can start.")
        return replace(self, status="running")

    def request_stop(self) -> "Run":
        if self.status in {"stopping", "stopped"}:
            return self
        if self.status != "running":
            raise ConflictError("This run is not running.")
        return replace(self, status="stopping")

    def accept_instruction(self, instruction: Instruction) -> "Run":
        if self.status != "running":
            raise ConflictError("This run no longer accepts live instructions.")
        if instruction.id == self.initial_instruction.id or any(
            entry.instruction.id == instruction.id for entry in self.live_inputs
        ):
            raise ConflictError("This instruction was already accepted.")
        return replace(self, live_inputs=(*self.live_inputs, RunInput(instruction)))

    def pending_instructions(self) -> list[Instruction]:
        return [entry.instruction for entry in self.live_inputs if not entry.delivered]

    def record_delivery(self, instruction_id: InstructionId) -> "Run":
        for index, entry in enumerate(self.live_inputs):
            if entry.instruction.id == instruction_id:
                if entry.delivered:
                    return self
                self._require_executing()
                entries = (
                    *self.live_inputs[:index],
                    replace(entry, delivered=True),
                    *self.live_inputs[index + 1 :],
                )
                return replace(self, live_inputs=entries)
        return self

    def finish(self, result: ExecutionResult) -> "Run":
        self._require_executing()
        if self.stop_requested and result != "failed":
            return replace(self, status="stopped")
        return replace(self, status=result)

    def recover_interruption(self) -> "Run":
        self._require_executing()
        return replace(self, status="interrupted")

    def _require_executing(self) -> None:
        if self.status not in {"running", "stopping"}:
            raise ConflictError("Only an executing run can finish or record delivery.")

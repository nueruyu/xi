from dataclasses import dataclass, replace
from typing import Literal

from .._ids import InstructionId, OutputId, RunId, SessionId
from ..exceptions import ConflictError
from ._instruction import Instruction
from ._run_summary import RunSummary

ExecutionResult = Literal["completed", "failed", "interrupted"]
RunStatus = Literal[
    "queued",
    "running",
    "stopping",
    "stopped",
    "cancelled",
    "completed",
    "failed",
    "interrupted",
]

RunClosureReason = ExecutionResult | Literal["process_lost"]
_FINISHED_EXECUTION_STATUSES: tuple[RunStatus, ...] = (
    "completed",
    "failed",
    "stopped",
    "interrupted",
)
_FINAL_STATUS: dict[tuple[RunStatus, RunClosureReason], RunStatus] = {
    ("running", "completed"): "completed",
    ("running", "failed"): "failed",
    ("running", "interrupted"): "interrupted",
    ("running", "process_lost"): "interrupted",
    ("stopping", "completed"): "stopped",
    ("stopping", "failed"): "failed",
    ("stopping", "interrupted"): "stopped",
    ("stopping", "process_lost"): "interrupted",
}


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
    status: RunStatus
    created_at: str
    live_inputs: tuple[RunInput, ...] = ()
    outcome_text: str | None = None
    summary: RunSummary | None = None
    final_output_ids: tuple[OutputId, ...] | None = None

    @classmethod
    def queue(
        cls,
        run_id: RunId,
        session_id: SessionId,
        instruction: Instruction,
    ) -> "Run":
        return cls(
            run_id,
            session_id,
            instruction,
            "queued",
            instruction.created_at,
        )

    @property
    def stop_requested(self) -> bool:
        return self.status == "stopping"

    def start(self) -> "Run":
        if self.status != "queued":
            raise ConflictError("Only a queued run can start.")
        return replace(self, status="running")

    def cancel_queued(self) -> "Run":
        if self.status == "cancelled":
            return self
        if self.status != "queued":
            raise ConflictError(
                "Only queued runs can be cancelled. Use Stop run for work in progress."
            )
        return replace(
            self, status="cancelled", outcome_text="Cancelled before execution."
        )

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

    def finish(
        self,
        result: RunClosureReason,
        text: str | None = None,
        final_output_ids: tuple[OutputId, ...] | None = None,
    ) -> "Run":
        self._require_executing()
        status = _FINAL_STATUS[self.status, result]
        references = final_output_ids if status == "completed" else None
        outcome = self.outcome_text if status == "stopped" else text
        return replace(
            self,
            status=status,
            outcome_text=None if references is not None else outcome,
            final_output_ids=references,
        )

    @property
    def has_finished_execution(self) -> bool:
        return self.status in _FINISHED_EXECUTION_STATUSES

    @property
    def terminal(self) -> bool:
        return self.has_finished_execution or self.status == "cancelled"

    @property
    def needs_summary(self) -> bool:
        return self.has_finished_execution and self.summary is None

    def with_summary(self, summary: RunSummary) -> "Run":
        if not self.has_finished_execution:
            raise ConflictError("Only a finished execution can be summarized.")
        return replace(self, summary=summary)

    def _require_executing(self) -> None:
        if self.status not in {"running", "stopping"}:
            raise ConflictError("Only an executing run can finish or record delivery.")

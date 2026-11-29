from collections.abc import Collection
from dataclasses import dataclass, replace
from typing import Literal

from .._ids import InstructionId, RunId, SessionId
from ..exceptions import ConflictError, RunStoppingError
from ._instruction import Instruction
from ._tool_execution import (
    ToolAccess,
    ToolExecution,
    ToolExecutionId,
    ToolExecutionOutcome,
    ToolSettlement,
)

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
    tools: tuple[ToolExecution, ...] = ()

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

    def tool(self, id: ToolExecutionId) -> ToolExecution:
        for tool in self.tools:
            if tool.id == id:
                return tool
        raise ConflictError("Unknown tool execution ID in this run.")

    def accept_tool(
        self, call_id: str, name: str, access: ToolAccess = ToolAccess.INDEPENDENT
    ) -> "Run":
        if self.status != "running":
            raise ConflictError("This run no longer accepts tools.")
        id = ToolExecutionId(self.id, call_id)
        if any(tool.id == id for tool in self.tools):
            raise ConflictError("This execution ID was already used in this run.")
        return replace(
            self, tools=(*self.tools, ToolExecution(id, name, access=access))
        )

    def _with_tool(self, changed: ToolExecution) -> "Run":
        return replace(
            self,
            tools=tuple(
                changed if item.id == changed.id else item for item in self.tools
            ),
        )

    def admit_tool(self, id: ToolExecutionId) -> tuple["Run", ToolExecutionId | None]:
        if self.stop_requested:
            raise RunStoppingError("This run is stopping.")
        if self.status != "running":
            raise ConflictError("This run no longer starts tools.")
        tool = self.tool(id)
        started = tool.start()
        if tool.access == ToolAccess.EXCLUSIVE_WORKSPACE:
            blocker = None
            for earlier in self.tools:
                if earlier.id == id:
                    break
                if earlier.access == ToolAccess.EXCLUSIVE_WORKSPACE and earlier.pending:
                    blocker = earlier.id
            if blocker is not None:
                return self, blocker
        return self._with_tool(started), None

    def report_tool_progress(
        self, id: ToolExecutionId, preview: dict[str, str]
    ) -> "Run":
        return self._with_tool(self.tool(id).report(preview))

    def settle_tool(
        self, id: ToolExecutionId, outcome: ToolExecutionOutcome, detail: str
    ) -> tuple["Run", ToolSettlement]:
        finished = self.tool(id).finish(outcome)
        return self._with_tool(finished), ToolSettlement(
            id, finished.name, outcome, detail
        )

    def pending_tools(self) -> tuple[ToolExecution, ...]:
        return tuple(tool for tool in self.tools if tool.pending)

    def abandon_tools(
        self,
        outcome: Literal["cancelled", "interrupted"],
        ids: Collection[ToolExecutionId] | None = None,
    ) -> tuple["Run", tuple[ToolSettlement, ...]]:
        detail = (
            "Tool execution was cancelled."
            if outcome == "cancelled"
            else "Tool execution was interrupted."
        )
        changes = {
            tool.id: tool.finish(outcome)
            for tool in self.pending_tools()
            if ids is None or tool.id in ids
        }
        if not changes:
            return self, ()
        updated = replace(
            self, tools=tuple(changes.get(tool.id, tool) for tool in self.tools)
        )
        return updated, tuple(
            ToolSettlement(tool.id, tool.name, outcome, detail)
            for tool in changes.values()
        )

    def close(
        self, result: ExecutionResult | Literal["process_lost"], text: str | None = None
    ) -> "RunClosure":
        self._require_executing()
        if result == "process_lost":
            run, facts = self.abandon_tools("interrupted")
            return RunClosure(
                replace(run, status="interrupted", outcome_text=text), facts
            )
        if self.stop_requested:
            run, facts = self.abandon_tools("cancelled")
            if result != "failed":
                return RunClosure(replace(run, status="stopped"), facts)
        elif result == "completed":
            if self.pending_tools():
                raise ConflictError("The run still has pending tool executions.")
            run, facts = self, ()
        else:
            run, facts = self.abandon_tools("interrupted")
        return RunClosure(replace(run, status=result, outcome_text=text), facts)

    def finish(self, result: ExecutionResult, text: str | None = None) -> "Run":
        return self.close(result, text).run

    def recover_interruption(self, reason: str | None = None) -> "Run":
        return self.close("process_lost", reason).run

    def _require_executing(self) -> None:
        if self.status not in {"running", "stopping"}:
            raise ConflictError("Only an executing run can finish or record delivery.")


@dataclass(frozen=True, slots=True)
class RunClosure:
    run: Run
    settlements: tuple[ToolSettlement, ...]

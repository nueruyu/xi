from dataclasses import dataclass

from ...domain.run import (
    InstructionId,
    Run,
    RunId,
    RunStatus,
    ToolExecutionId,
    ToolExecutionState,
    is_tool_pending,
)
from ._usage import ModelUsage, SessionUsage


@dataclass(frozen=True, slots=True)
class InstructionDeliveryView:
    id: InstructionId
    prompt: str
    delivered: bool
    prompt_ref: InstructionId | None = None


@dataclass(frozen=True, slots=True)
class RunView:
    id: RunId
    prompt: str
    status: RunStatus
    created_at: str
    follow_ups: tuple[InstructionDeliveryView, ...]
    prompt_ref: InstructionId | None = None
    usage: ModelUsage | None = None


def run_view(run: Run) -> RunView:
    return RunView(
        run.id,
        run.initial_instruction.prompt,
        run.status,
        run.created_at,
        tuple(
            InstructionDeliveryView(
                entry.instruction.id, entry.instruction.prompt, entry.delivered
            )
            for entry in run.live_inputs
        ),
    )


@dataclass(frozen=True, slots=True)
class SessionRunPage:
    runs: tuple[RunView, ...]
    session_usage: SessionUsage | None


@dataclass(frozen=True, slots=True)
class ToolOutputPreview:
    stdout: str | None = None
    stderr: str | None = None


@dataclass(frozen=True, slots=True)
class ToolExecutionView:
    id: ToolExecutionId
    name: str
    state: ToolExecutionState
    preview: ToolOutputPreview | None = None

    @property
    def pending(self) -> bool:
        return is_tool_pending(self.state)

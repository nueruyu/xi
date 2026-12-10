from dataclasses import dataclass

from ...domain.run import (
    InstructionId,
    Run,
    RunId,
    RunStatus,
    RunSummary,
)
from ._metrics import AgentMetrics
from ._usage import SessionUsage, UsageBreakdown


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
    usage: UsageBreakdown | None = None
    metrics: AgentMetrics | None = None
    summary: RunSummary | None = None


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

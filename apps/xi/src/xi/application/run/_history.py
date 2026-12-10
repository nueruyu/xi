from ...domain.run import InstructionId, Run, RunId, RunStatus
from .. import HistoryRecorder

_STATUS_TEXT: dict[RunStatus, tuple[str, str]] = {
    "queued": ("queued", "Instruction queued."),
    "running": ("started", "Run started."),
    "stopping": ("stopping", "Stop requested."),
    "stopped": ("stopped", "Run stopped. Workspace changes were kept."),
}


async def record_status(history: HistoryRecorder, run: Run) -> None:
    kind, text = _STATUS_TEXT.get(run.status, (run.status, run.outcome_text or ""))
    await history.record(run.id, kind, text, final_output_ids=run.final_output_ids)


async def record_follow_up(
    history: HistoryRecorder,
    run_id: RunId,
    instruction_id: InstructionId,
    *,
    delivered: bool,
) -> None:
    kind = "follow_up_delivered" if delivered else "follow_up_accepted"
    await history.record(run_id, kind, "", instruction_id.value)

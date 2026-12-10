from ...domain.publication import PublishedEffect, PublishedPullRequest
from ...domain.run import Run, RunStatus

_STATUS_TEXT: dict[RunStatus, tuple[str, str]] = {
    "queued": ("queued", "Instruction queued."),
    "running": ("started", "Run started."),
    "stopping": ("stopping", "Stop requested."),
    "stopped": ("stopped", "Run stopped. Workspace changes were kept."),
}


def run_history_changes(
    previous: Run | None, run: Run
) -> list[tuple[str, str, str | None]]:
    events: list[tuple[str, str, str | None]] = []
    if previous is None:
        if run.status == "queued":
            events.append((*_STATUS_TEXT["queued"], None))
        return events
    if run.status != previous.status:
        kind, text = _STATUS_TEXT.get(run.status, (run.status, run.outcome_text or ""))
        events.append((kind, text, None))
    previous_inputs = {entry.instruction.id: entry for entry in previous.live_inputs}
    for entry in run.live_inputs:
        old = previous_inputs.get(entry.instruction.id)
        if old is None:
            events.append(("follow_up_accepted", "", entry.instruction.id.value))
        elif not old.delivered and entry.delivered:
            events.append(("follow_up_delivered", "", entry.instruction.id.value))
    return events


def publication_history(effect: PublishedEffect) -> tuple[str, str, str | None]:
    if isinstance(effect, PublishedPullRequest):
        return "pull_request", effect.url, effect.title
    return "pushed", effect.commit, None

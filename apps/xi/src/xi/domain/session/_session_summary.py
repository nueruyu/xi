from dataclasses import dataclass

from .._ids import RunId


@dataclass(frozen=True, slots=True)
class SessionSummary:
    title: str | None
    content: str


@dataclass(frozen=True, slots=True)
class SessionSummaryCheckpoint:
    run_id: RunId | None
    summary: SessionSummary

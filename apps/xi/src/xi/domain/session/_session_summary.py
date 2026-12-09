from dataclasses import dataclass

from .._ids import RunId
from ..run import RunSummary


@dataclass(frozen=True, slots=True)
class SessionSummary:
    title: str | None
    content: str


@dataclass(frozen=True, slots=True)
class SessionSummaryInput:
    run_id: RunId
    created_at: str
    summary: RunSummary


@dataclass(frozen=True, slots=True)
class SessionSummaryCheckpoint:
    run_id: RunId | None
    summary: SessionSummary

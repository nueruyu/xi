from dataclasses import dataclass
from typing import Literal

from ...domain.run import RunId

ObservationKind = Literal[
    "workspace",
    "tool_call",
    "tool_result",
    "text",
    "commit",
    "diff",
    "diff_unavailable",
]


@dataclass(frozen=True, slots=True)
class RunObservation:
    run_id: RunId
    kind: ObservationKind
    text: str = ""
    detail: str | None = None
    repository: str | None = None


@dataclass(frozen=True, slots=True)
class ActivityEntry:
    id: int
    run_id: RunId
    kind: str
    text: str
    detail: str | None
    repository: str | None

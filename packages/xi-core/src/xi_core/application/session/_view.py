from dataclasses import dataclass
from typing import Literal

from ...domain.environment import EnvironmentId
from ...domain.run import RunId
from ...domain.session import SessionId
from ..run import RunView


@dataclass(frozen=True, slots=True)
class SessionView:
    id: SessionId
    environment_id: EnvironmentId
    environment_name: str
    repositories: tuple[str, ...]
    title: str
    created_at: str
    deleting: bool


@dataclass(frozen=True, slots=True)
class SessionListItem:
    session: SessionView
    active_state: Literal["running", "stopping"] | None
    queued_runs: int
    last_event_id: int = 0


@dataclass(frozen=True, slots=True)
class SessionTimelineEntry:
    cursor: int
    run_id: RunId
    kind: str
    text: str
    detail: str | None
    repository: str | None
    tool_call_id: str | None = None
    observed_at: str | None = None
    detail_deferred: bool = False
    text_deferred: bool = False
    diff_lines: int | None = None


@dataclass(frozen=True, slots=True)
class SessionDetail:
    session: SessionView
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]
    history_through: int | None = None

from dataclasses import dataclass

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
class SessionTimelineEntry:
    cursor: int
    run_id: RunId
    kind: str
    text: str
    detail: str | None
    repository: str | None


@dataclass(frozen=True, slots=True)
class SessionDetail:
    session: SessionView
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]

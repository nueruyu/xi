from dataclasses import dataclass
from typing import Literal

from ...domain.environment import EnvironmentId
from ...domain.run import RunId
from ...domain.session import SessionId
from ..history import SessionTimelineEntry, ToolHistorySummary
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
class ConversationStart:
    covered_run_ids: tuple[RunId, ...]
    live_resume_cursor: int


@dataclass(frozen=True, slots=True)
class SessionDetail:
    session: SessionView
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]
    history_through: int | None = None
    conversation_start: ConversationStart | None = None
    tool_history_summaries: tuple[ToolHistorySummary, ...] = ()

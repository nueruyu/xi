from dataclasses import dataclass
from typing import Literal

from ...domain.environment import EnvironmentId
from ...domain.run import RunId
from ...domain.session import SessionId, SessionSummary
from ..history import SessionTimelineEntry, ToolHistorySummary
from ..run import RunView, SessionUsage


@dataclass(frozen=True, slots=True)
class SessionView:
    id: SessionId
    environment_id: EnvironmentId
    environment_name: str
    repositories: tuple[str, ...]
    title: str | None
    created_at: str
    deleting: bool
    summary_title: str | None = None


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


ConversationPageDirection = Literal["latest", "before", "after", "at"]


@dataclass(frozen=True, slots=True)
class ConversationPageRequest:
    direction: ConversationPageDirection
    anchor: RunId | None


@dataclass(frozen=True, slots=True)
class ConversationPage:
    first_run_number: int
    total_runs: int
    active_run_id: RunId | None
    active_status: Literal["running", "stopping"] | None
    queued_runs: int
    session_usage: SessionUsage | None


@dataclass(frozen=True, slots=True)
class SessionHistory:
    session: SessionView
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]
    summary: SessionSummary | None = None


@dataclass(frozen=True, slots=True)
class ConversationSnapshot:
    session: SessionView
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]
    conversation_start: ConversationStart
    conversation_page: ConversationPage
    tool_history_summaries: tuple[ToolHistorySummary, ...] = ()
    summary: SessionSummary | None = None


@dataclass(frozen=True, slots=True)
class SessionHistoryIndex:
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]


@dataclass(frozen=True, slots=True)
class SessionRunIndex:
    session: SessionView
    runs: tuple[RunView, ...]
    summary: SessionSummary | None = None


@dataclass(frozen=True, slots=True)
class RunHistory:
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]
    history_through: int | None = None

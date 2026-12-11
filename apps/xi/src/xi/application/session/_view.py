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
class RunPageStart:
    covered_run_ids: tuple[RunId, ...]
    live_resume_cursor: int


RunPageDirection = Literal["latest", "before", "after", "at"]


@dataclass(frozen=True, slots=True)
class RunPageRequest:
    direction: RunPageDirection
    anchor: RunId | None


@dataclass(frozen=True, slots=True)
class RunPageInfo:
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
class RunPage:
    session: SessionView
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]
    run_page_start: RunPageStart
    run_page_info: RunPageInfo
    tool_history_summaries: tuple[ToolHistorySummary, ...] = ()
    summary: SessionSummary | None = None


@dataclass(frozen=True, slots=True)
class SearchableMessages:
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]


@dataclass(frozen=True, slots=True)
class SessionChanges:
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]


@dataclass(frozen=True, slots=True)
class RunList:
    session: SessionView
    runs: tuple[RunView, ...]
    summary: SessionSummary | None = None


@dataclass(frozen=True, slots=True)
class RunEventPage:
    runs: tuple[RunView, ...]
    timeline: tuple[SessionTimelineEntry, ...]
    history_through: int | None = None

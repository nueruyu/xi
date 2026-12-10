from dataclasses import dataclass

from ...domain.run import RunId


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
    activity_id: int | None = None
    output_id: str | None = None
    final_output_ids: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class RunHistoryPage:
    entries: tuple[SessionTimelineEntry, ...]
    next_cursor: int | None


@dataclass(frozen=True, slots=True)
class ToolHistoryGroup:
    id: int
    first_event_id: int
    calls: int
    failed: int
    cancelled: int
    interrupted: int


@dataclass(frozen=True, slots=True)
class ToolHistorySummary:
    run_id: RunId
    through_event_id: int
    event_count: int
    calls: int
    failed: int
    cancelled: int
    interrupted: int
    groups: tuple[ToolHistoryGroup, ...] = ()

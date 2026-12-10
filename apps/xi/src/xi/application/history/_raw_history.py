from dataclasses import dataclass

MAX_HISTORY_PAGE_ITEMS = 20
DEFAULT_HISTORY_PAGE_ITEMS = 5
MAX_HISTORY_QUERY_BYTES = 256


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    run_id: str
    reference: str
    kind: str
    field: str
    offset: int
    total_bytes: int
    text: str
    cursor: str
    tool: str | None = None
    execution_id: str | None = None
    repository: str | None = None
    delivered: bool | None = None
    snippet_offset: int | None = None
    output_id: str | None = None
    final_output_ids: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class HistoryPage:
    entries: tuple[HistoryEntry, ...]
    next_cursor: str | None
    unavailable_outputs: int = 0


def validate_history_limit(limit: int) -> None:
    if not 0 < limit <= MAX_HISTORY_PAGE_ITEMS:
        raise ValueError(
            f"History limit must be between 1 and {MAX_HISTORY_PAGE_ITEMS}."
        )

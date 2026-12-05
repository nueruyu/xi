import json
from dataclasses import asdict, dataclass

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


def history_record_text(entry: HistoryEntry) -> str:
    fields = {
        key: value
        for key, value in asdict(entry).items()
        if key not in {"run_id", "cursor"} and value is not None
    }
    return json.dumps(fields, ensure_ascii=False)

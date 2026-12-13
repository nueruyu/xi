import json
from dataclasses import asdict

from ...application.history import HistoryEntry

PARTIAL_HISTORY = "\nPartial original history; retrieve remaining records by Run ID."


def render_history_record(entry: HistoryEntry) -> str:
    fields = {
        key: value
        for key, value in asdict(entry).items()
        if key not in {"run_id", "cursor"} and value is not None
    }
    return json.dumps(fields, ensure_ascii=False)


def render_run_summary(status: str, title: str, content: str | None = None) -> str:
    header = f"Run status: {status}\n{title}"
    return f"{header}\n{content}" if content is not None else header


def original_history_header(status: str) -> str:
    return f"Run status: {status}\nOriginal recorded history (summary unavailable):"


def render_instruction_preview(status: str, preview: str, *, truncated: bool) -> str:
    text = preview + ("..." if truncated else "")
    return f"{original_history_header(status)}\nInitial instruction: {text}"

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from agent_context import ContextBudget, ContextEntry, ContextSource, read_excerpt

from ...domain.run import RunId
from ...domain.session import SessionId
from ..sqlite import SqliteDatabase, SqliteRunHistory
from ._history import history_records

_RAW_FALLBACK_TOKENS = 4096
_INSTRUCTION_PREVIEW_CHARS = 240
_PARTIAL_HISTORY = "\nPartial original history; retrieve remaining records by Run ID."


class _Representation(StrEnum):
    SUMMARY = "summary"
    TITLE = "title"
    HISTORY = "history"
    PREVIEW = "preview"
    REFERENCE = "reference"


@dataclass(frozen=True, slots=True)
class _RunSource:
    status: str
    summarized: bool


class SqliteContextSource(ContextSource):
    def __init__(
        self,
        database: SqliteDatabase,
        history: SqliteRunHistory,
        session_id: SessionId,
        run_id: RunId,
        budget: ContextBudget,
        *,
        summaries_only: bool = False,
        after_run_id: RunId | None = None,
        include_current: bool = False,
    ) -> None:
        self._database = database
        self._history = history
        self._session_id = session_id
        self._run_id = run_id
        self._budget = budget
        self._summaries_only = summaries_only
        self._after_run_id = after_run_id
        self._include_current = include_current
        self._sources: dict[str, _RunSource] = {}

    async def list_entries(self) -> Sequence[ContextEntry]:
        async with self._database.connection() as connection:
            result = await connection.exec_driver_sql(
                """SELECT id, status,
                          summary_title IS NOT NULL AND summary IS NOT NULL AS summarized
                   FROM runs WHERE session_id = ?
                     AND status IN ('completed', 'failed', 'stopped', 'interrupted')
                     AND rowid > coalesce(
                         (SELECT rowid FROM runs WHERE id = ? AND session_id = ?), 0
                     )
                     AND rowid <= (
                         SELECT rowid FROM runs WHERE id = ? AND session_id = ?
                     ) - ?
                     AND (NOT ? OR (summary_title IS NOT NULL AND summary IS NOT NULL))
                   ORDER BY rowid""",
                (
                    self._session_id.value,
                    self._after_run_id.value if self._after_run_id else None,
                    self._session_id.value,
                    self._run_id.value,
                    self._session_id.value,
                    int(not self._include_current),
                    self._summaries_only,
                ),
            )
        self._sources = {
            str(row["id"]): _RunSource(str(row["status"]), bool(row["summarized"]))
            for row in result.mappings()
        }
        return tuple(
            ContextEntry(
                reference,
                self._representations(source),
                priority=priority,
                required=self._include_current and reference == self._run_id.value,
            )
            for priority, (reference, source) in enumerate(self._sources.items())
        )

    def _representations(self, source: _RunSource) -> tuple[str, ...]:
        if self._summaries_only:
            return (_Representation.SUMMARY, _Representation.TITLE)
        if source.summarized:
            return (
                _Representation.SUMMARY,
                _Representation.TITLE,
                _Representation.REFERENCE,
            )
        return (
            _Representation.HISTORY,
            _Representation.PREVIEW,
            _Representation.REFERENCE,
        )

    async def load(
        self, reference: str, representation: str, *, max_tokens: int
    ) -> str | None:
        source = self._sources.get(reference)
        if source is None:
            return None
        if representation == _Representation.REFERENCE:
            return ""
        header = f"Run status: {source.status}"
        if representation in {_Representation.SUMMARY, _Representation.TITLE}:
            content = await self._summary(
                reference, header, full=representation == _Representation.SUMMARY
            )
        else:
            label = f"{header}\nOriginal recorded history (summary unavailable):"
            if representation == _Representation.HISTORY:
                content = await read_excerpt(
                    history_records(self._history, self._session_id, RunId(reference)),
                    self._budget,
                    max_tokens=min(_RAW_FALLBACK_TOKENS, max_tokens),
                    prefix=label,
                    truncated_suffix=_PARTIAL_HISTORY,
                )
            elif representation == _Representation.PREVIEW:
                content = await self._preview(reference, label)
            else:
                return None
        if content is None or self._budget.estimate(content) > max_tokens:
            return None
        return content

    async def _summary(self, reference: str, header: str, *, full: bool) -> str | None:
        async with self._database.connection() as connection:
            result = await connection.exec_driver_sql(
                """SELECT summary_title, CASE WHEN ? THEN summary END AS body
                   FROM runs WHERE session_id = ? AND id = ?""",
                (full, self._session_id.value, reference),
            )
            row = result.mappings().one_or_none()
        if row is None or row["summary_title"] is None:
            return None
        title = f"{header}\n{row['summary_title']}"
        if full:
            return f"{title}\n{row['body']}" if row["body"] is not None else None
        return title

    async def _preview(self, reference: str, label: str) -> str | None:
        async with self._database.connection() as connection:
            result = await connection.exec_driver_sql(
                """SELECT substr(i.prompt, 1, ?) AS preview, length(i.prompt) AS length
                   FROM runs r JOIN instructions i ON i.id = r.initial_instruction_id
                   WHERE r.session_id = ? AND r.id = ?""",
                (_INSTRUCTION_PREVIEW_CHARS, self._session_id.value, reference),
            )
            row = result.mappings().one_or_none()
        if row is None:
            return None
        text = str(row["preview"])
        if len(text) < row["length"]:
            text += "..."
        return f"{label}\nInitial instruction: {text}"

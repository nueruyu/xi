from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from agent_context import ContextBudget, ContextEntry, ContextSource, read_excerpt
from sqlalchemy import Integer, func, literal, literal_column, select
from xi_db import instructions, runs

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
        row_id = literal_column("runs.rowid", Integer)
        current = (
            select(row_id)
            .where(
                runs.c.id == self._run_id.value,
                runs.c.session_id == self._session_id.value,
            )
            .correlate(None)
            .scalar_subquery()
        )
        summarized = runs.c.summary_title.is_not(None) & runs.c.summary.is_not(None)
        statement = (
            select(runs.c.id, runs.c.status, summarized.label("summarized"))
            .where(
                runs.c.session_id == self._session_id.value,
                runs.c.status.in_(("completed", "failed", "stopped", "interrupted")),
                row_id <= current if self._include_current else row_id < current,
            )
            .order_by(row_id)
        )
        if self._after_run_id is not None:
            after = (
                select(row_id)
                .where(
                    runs.c.id == self._after_run_id.value,
                    runs.c.session_id == self._session_id.value,
                )
                .correlate(None)
                .scalar_subquery()
            )
            statement = statement.where(row_id > func.coalesce(after, 0))
        if self._summaries_only:
            statement = statement.where(summarized)
        async with self._database.connection() as connection:
            result = await connection.execute(statement)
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
            body = runs.c.summary if full else literal(None)
            result = await connection.execute(
                select(runs.c.summary_title, body.label("body")).where(
                    runs.c.session_id == self._session_id.value,
                    runs.c.id == reference,
                )
            )
            row = result.mappings().one_or_none()
        if row is None or row["summary_title"] is None:
            return None
        title = f"{header}\n{row['summary_title']}"
        if full:
            return f"{title}\n{row['body']}" if row["body"] is not None else None
        return title

    async def _preview(self, reference: str, label: str) -> str | None:
        preview = func.substr(instructions.c.prompt, 1, _INSTRUCTION_PREVIEW_CHARS)
        async with self._database.connection() as connection:
            result = await connection.execute(
                select(
                    preview.label("preview"),
                    func.length(instructions.c.prompt).label("length"),
                )
                .select_from(
                    runs.join(
                        instructions, instructions.c.id == runs.c.initial_instruction_id
                    )
                )
                .where(
                    runs.c.session_id == self._session_id.value,
                    runs.c.id == reference,
                )
            )
            row = result.mappings().one_or_none()
        if row is None:
            return None
        text = str(row["preview"])
        if len(text) < row["length"]:
            text += "..."
        return f"{label}\nInitial instruction: {text}"

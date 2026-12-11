import json
from bisect import bisect_right
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncConnection
from xi_db import run_events, runs

from ...application.history import HistoryEntry, HistoryPage
from ...application.tool_execution import OutputPage, OutputStream, ToolOutputStore
from ...domain.run import RunId
from ...domain.session import SessionId
from ...domain.tool_execution import ToolExecutionId
from ._database import SqliteDatabase
from ._queries import run_rowid
from ._raw_history_cursor import HistoryCursor
from ._raw_history_records import HISTORY_RECORDS, HistoryRecord

_MAX_RECORDS_PER_PAGE = 64
_HISTORY_PAGE_ITEMS = 20
_MAX_SCAN_BYTES = 1 << 20
_READ_CHUNK_BYTES = 1024
_READ_ESCAPED_CHARS = 1200
_MATCH_CONTEXT_BYTES = 80
_TEXT_FIELD_COUNT = 2
_OUTPUT_FIELDS: tuple[OutputStream, ...] = ("stdout", "stderr")


def _read_chunk(data: bytes, offset: int) -> tuple[str, int]:
    if offset < len(data) and data[offset] & 0xC0 == 0x80:
        raise ValueError("History cursor is inside a UTF-8 character.")
    text = data[offset : offset + _READ_CHUNK_BYTES].decode("utf-8", errors="ignore")
    length = (
        bisect_right(
            range(len(text) + 1),
            _READ_ESCAPED_CHARS,
            key=lambda size: len(json.dumps(text[:size])),
        )
        - 1
    )
    text = text[:length]
    return text, len(text.encode("utf-8"))


class SqliteRunHistory:
    def __init__(self, db: SqliteDatabase, outputs: ToolOutputStore) -> None:
        self._db = db
        self._outputs = outputs

    async def _snapshot(
        self,
        connection: AsyncConnection,
        session: SessionId,
        run: RunId | None,
        token: str | None,
    ) -> HistoryCursor:
        if token is not None:
            snapshot = HistoryCursor.decode(token)
            if run is not None:
                position = await connection.scalar(
                    select(run_rowid).where(
                        runs.c.session_id == session.value, runs.c.id == run.value
                    )
                )
                if position is None or snapshot.run_order != position:
                    raise ValueError("History cursor does not refer to this run.")
            return snapshot
        result = await connection.execute(
            select(
                func.coalesce(func.max(run_rowid), 0),
                func.coalesce(func.max(run_events.c.id), 0),
            )
            .outerjoin_from(runs, run_events, run_events.c.run_id == runs.c.id)
            .where(runs.c.session_id == session.value)
        )
        through_run, through_event = result.one()
        return HistoryCursor(0, -1, "", 0, 0, through_run, through_event)

    @asynccontextmanager
    async def _records(
        self,
        session: SessionId,
        run: RunId | None,
        tool: str | None,
        kind: str | None,
        token: str | None,
    ) -> AsyncGenerator[tuple[HistoryCursor, AsyncGenerator[HistoryRecord, None]]]:
        async with self._db.connection() as connection:
            await connection.exec_driver_sql("BEGIN")
            snapshot = await self._snapshot(connection, session, run, token)
            async with connection.stream(
                text(HISTORY_RECORDS),
                {
                    "session": session.value,
                    "run": run.value if run is not None else None,
                    "tool": tool,
                    "kind": kind,
                    "start_run": snapshot.run_order,
                    "position": snapshot.position,
                    "reference": snapshot.reference,
                    "through_run": snapshot.through_run,
                    "through_event": snapshot.through_event,
                    "record_limit": _MAX_RECORDS_PER_PAGE + 1,
                },
            ) as rows:

                async def records() -> AsyncGenerator[HistoryRecord, None]:
                    async for row in rows.mappings():
                        yield HistoryRecord.from_row(row)

                yield snapshot, records()

    async def read(
        self,
        session_id: SessionId,
        run_id: RunId,
        cursor: str | None,
        limit: int,
    ) -> HistoryPage:
        entries: list[HistoryEntry] = []
        async with self._records(session_id, run_id, None, None, cursor) as (
            snapshot,
            records,
        ):
            if snapshot.field >= _TEXT_FIELD_COUNT:
                raise ValueError("Use xic output-read for saved stdout or stderr.")
            count = 0
            async for record in records:
                field, offset = record.start(snapshot)
                if count >= _MAX_RECORDS_PER_PAGE:
                    return HistoryPage(
                        tuple(entries), record.cursor(snapshot, field, offset).encode()
                    )
                count += 1
                for index in range(field, _TEXT_FIELD_COUNT):
                    data = record.content(index)
                    start = offset if index == field else 0
                    if data is None:
                        continue
                    if start > len(data):
                        raise ValueError("History offset exceeds the record size.")
                    if len(entries) >= limit:
                        return HistoryPage(
                            tuple(entries),
                            record.cursor(snapshot, index, start).encode(),
                        )
                    text, size = _read_chunk(data, start)
                    entries.append(
                        record.entry(snapshot, index, start, len(data), text)
                    )
                    end = start + size
                    if end < len(data):
                        return HistoryPage(
                            tuple(entries), record.cursor(snapshot, index, end).encode()
                        )
            return HistoryPage(tuple(entries), None)

    async def summarized_executions(
        self, session_id: SessionId, run_id: RunId
    ) -> frozenset[str]:
        launch = run_events.alias("launch")
        statement = (
            select(launch.c.tool_execution_id)
            .select_from(
                run_events.join(
                    launch,
                    (launch.c.run_id == run_events.c.run_id)
                    & (launch.c.tool_call_id == run_events.c.tool_call_id)
                    & (launch.c.text == run_events.c.text)
                    & launch.c.tool_execution_id.is_not(None),
                ).join(runs, runs.c.id == run_events.c.run_id)
            )
            .where(
                runs.c.session_id == session_id.value,
                run_events.c.run_id == run_id.value,
                run_events.c.kind == "tool_output_summary",
            )
        )
        async with self._db.connection() as connection:
            result = await connection.execute(statement)
            return frozenset(str(value) for value in result.scalars())

    async def records(
        self, session_id: SessionId, run_id: RunId
    ) -> AsyncIterator[HistoryEntry]:
        cursor = None
        while True:
            page = await self.read(session_id, run_id, cursor, _HISTORY_PAGE_ITEMS)
            for entry in page.entries:
                yield entry
            if page.next_cursor is None:
                return
            if page.next_cursor == cursor:
                raise RuntimeError("History pagination did not advance.")
            cursor = page.next_cursor

    async def _window(
        self,
        session: SessionId,
        record: HistoryRecord,
        field: int,
        offset: int,
        size: int,
    ) -> OutputPage | None:
        if field < _TEXT_FIELD_COUNT:
            data = record.content(field)
            if data is None:
                return None
            return OutputPage(data[offset : offset + size], offset, len(data))
        if record.execution_id is None:
            return None
        stream = _OUTPUT_FIELDS[field - _TEXT_FIELD_COUNT]
        return await self._outputs.read(
            session, ToolExecutionId(record.execution_id), stream, offset, size
        )

    async def search(
        self,
        session_id: SessionId,
        query: str,
        run_id: RunId | None,
        tool: str | None,
        kind: str | None,
        cursor: str | None,
        limit: int,
    ) -> HistoryPage:
        pattern = query.encode("utf-8")
        entries: list[HistoryEntry] = []
        remaining = _MAX_SCAN_BYTES
        unavailable = 0
        async with self._records(session_id, run_id, tool, kind, cursor) as (
            snapshot,
            records,
        ):
            count = 0
            async for record in records:
                field, offset = record.start(snapshot)
                if count >= _MAX_RECORDS_PER_PAGE or remaining == 0:
                    return HistoryPage(
                        tuple(entries),
                        record.cursor(snapshot, field, offset).encode(),
                        unavailable,
                    )
                count += 1
                fields = (
                    _TEXT_FIELD_COUNT + len(_OUTPUT_FIELDS)
                    if record.saved_output
                    else _TEXT_FIELD_COUNT
                )
                for index in range(field, fields):
                    start = offset if index == field else 0
                    if remaining <= 0:
                        return HistoryPage(
                            tuple(entries),
                            record.cursor(snapshot, index, start).encode(),
                            unavailable,
                        )
                    try:
                        window = await self._window(
                            session_id,
                            record,
                            index,
                            start,
                            remaining + len(pattern) - 1 + _MATCH_CONTEXT_BYTES,
                        )
                    except ValueError:
                        if index < _TEXT_FIELD_COUNT:
                            raise
                        unavailable += 1
                        continue
                    if window is None:
                        continue
                    scan = min(remaining, len(window.data))
                    match = 0
                    while (match := window.data.find(pattern, match)) >= 0:
                        if match >= scan:
                            break
                        absolute = window.offset + match
                        before = max(0, match - _MATCH_CONTEXT_BYTES)
                        after = match + len(pattern) + _MATCH_CONTEXT_BYTES
                        entries.append(
                            record.entry(
                                snapshot,
                                index,
                                absolute,
                                window.total_bytes,
                                window.data[before:after].decode(
                                    "utf-8", errors="replace"
                                ),
                                snippet_offset=window.offset + before,
                            )
                        )
                        match += len(pattern)
                        if len(entries) >= limit:
                            return HistoryPage(
                                tuple(entries),
                                record.cursor(
                                    snapshot, index, window.offset + match
                                ).encode(),
                                unavailable,
                            )
                    remaining -= scan
                    end = window.offset + scan
                    if end < window.total_bytes:
                        return HistoryPage(
                            tuple(entries),
                            record.cursor(snapshot, index, end).encode(),
                            unavailable,
                        )
            return HistoryPage(tuple(entries), None, unavailable)

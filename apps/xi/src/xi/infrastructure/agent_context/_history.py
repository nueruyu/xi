from collections.abc import AsyncIterator

from ...domain.run import RunId
from ...domain.session import SessionId
from ..agent_interface import render_history_record
from ..sqlite import SqliteRunHistory


async def history_records(
    history: SqliteRunHistory,
    session_id: SessionId,
    run_id: RunId,
    *,
    prefer_tool_summaries: bool = False,
) -> AsyncIterator[str]:
    async for entry in history.records(
        session_id, run_id, prefer_tool_summaries=prefer_tool_summaries
    ):
        if entry.kind in {"inference_started", "inference_finished"}:
            continue
        yield render_history_record(entry)

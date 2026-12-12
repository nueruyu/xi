import json
from collections.abc import AsyncIterator
from dataclasses import asdict

from ...domain.run import RunId
from ...domain.session import SessionId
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
        fields = {
            key: value
            for key, value in asdict(entry).items()
            if key not in {"run_id", "cursor"} and value is not None
        }
        yield json.dumps(fields, ensure_ascii=False)

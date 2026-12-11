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
    summarized = (
        await history.summarized_executions(session_id, run_id)
        if prefer_tool_summaries
        else frozenset[str]()
    )
    async for entry in history.records(session_id, run_id):
        if (
            entry.execution_id in summarized
            and entry.kind
            in {"tool_result", "tool_error", "tool_cancelled", "tool_interrupted"}
            and entry.field == "detail"
        ):
            continue
        fields = {
            key: value
            for key, value in asdict(entry).items()
            if key not in {"run_id", "cursor"} and value is not None
        }
        yield json.dumps(fields, ensure_ascii=False)

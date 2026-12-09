import json
from collections import Counter
from dataclasses import replace

from sqlalchemy import text
from sqlalchemy.engine import RowMapping as Row
from sqlalchemy.ext.asyncio import AsyncConnection

from ...application.history import ToolHistoryGroup, ToolHistorySummary
from ._timeline_projection import TOOL_EVENTS

_OUTCOMES = {"tool_result", "tool_error", "tool_cancelled", "tool_interrupted"}


class _ToolGroups:
    def __init__(self) -> None:
        self._first_events: dict[int, int] = {}
        self._groups: dict[int, Counter[str]] = {}
        self._calls: dict[str, str] = {}
        self._outcomes: dict[str, str] = {}

    def record(self, row: Row) -> None:
        activity_id = int(row["activity_id"])
        self._first_events.setdefault(activity_id, int(row["id"]))
        kind: str = row["kind"]
        if kind in ("reasoning", "tool_progress"):
            return

        call_id: str | None = row["tool_call_id"]
        name: str = row["tool_name"]
        if kind == "tool_call" and call_id:
            self._calls[call_id] = name
            self._outcomes.pop(call_id, None)
        elif call_id and (kind in _OUTCOMES or kind == "tool_started"):
            call = self._calls.get(call_id)
            if call == name:
                if kind == "tool_started":
                    return
                counts = self._groups[activity_id]
                previous = self._outcomes.get(call_id)
                if previous is not None:
                    counts[previous] -= 1
                self._outcomes[call_id] = kind

        self._groups.setdefault(activity_id, Counter())[kind] += 1

    def summaries(self) -> tuple[ToolHistoryGroup, ...]:
        return tuple(
            ToolHistoryGroup(
                activity_id,
                self._first_events[activity_id],
                counts["tool_call"] + counts["tool_reply"] + counts["tool_rejected"],
                counts["tool_error"] + counts["tool_rejected"],
                counts["tool_cancelled"],
                counts["tool_interrupted"],
            )
            for activity_id, counts in sorted(self._groups.items())
        )


async def with_tool_history_groups(
    connection: AsyncConnection, summaries: list[ToolHistorySummary]
) -> list[ToolHistorySummary]:
    if not summaries:
        return summaries
    groups = {summary.run_id.value: _ToolGroups() for summary in summaries}
    # Read only ordering metadata and tool names, never arguments or output bodies.
    statement = text(
        f"""SELECT e.run_id, e.id, e.kind, e.tool_call_id, e.activity_id,
                   CASE WHEN {TOOL_EVENTS} THEN e.text ELSE '' END AS tool_name
            FROM run_events e
            WHERE e.run_id IN (SELECT value FROM json_each(:runs)) AND e.activity_id IS NOT NULL
            ORDER BY e.run_id, e.id"""
    )
    async with connection.stream(
        statement, {"runs": json.dumps(list(groups))}
    ) as cursor:
        async for row in cursor.mappings():
            groups[str(row["run_id"])].record(row)
    return [
        replace(summary, groups=groups[summary.run_id.value].summaries())
        for summary in summaries
    ]

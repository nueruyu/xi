import json
from collections import Counter
from dataclasses import replace

from aiosqlite import Connection, Row

from ...application.history import (
    TOOL_EVENT_STATES,
    ToolHistoryGroup,
    ToolHistorySummary,
)
from ._timeline_projection import TOOL_EVENTS, VISIBLE_MESSAGES

_HIDDEN = {
    "queued",
    "started",
    "usage_updated",
    "workspace",
    "diff",
    "diff_unavailable",
    "diff_summary",
    "run_diff",
    "run_diff_summary",
    "run_diff_unavailable",
}
_TOOL_KINDS = {*TOOL_EVENT_STATES, "tool_progress", "tool_reply", "tool_rejected"}
_OUTCOMES = {"tool_result", "tool_error", "tool_cancelled", "tool_interrupted"}


class _ToolGroups:
    def __init__(self) -> None:
        self._boundary = 0
        self._groups: dict[int, Counter[str]] = {}
        self._calls: dict[str, tuple[int, str]] = {}
        self._outcomes: dict[str, str] = {}

    def record(self, row: Row) -> None:
        kind: str = row["kind"]
        if kind not in _TOOL_KINDS:
            if kind not in _HIDDEN and kind != "reasoning":
                self._boundary = int(row["id"])
            return
        if kind == "tool_progress":
            return

        call_id: str | None = row["tool_call_id"]
        name: str = row["tool_name"]
        boundary = self._boundary
        if kind == "tool_call" and call_id:
            self._calls[call_id] = (boundary, name)
            self._outcomes.pop(call_id, None)
        elif call_id and (kind in _OUTCOMES or kind == "tool_started"):
            call = self._calls.get(call_id)
            if call is not None and call[1] == name:
                boundary = call[0]
                if kind == "tool_started":
                    return
                counts = self._groups[boundary]
                previous = self._outcomes.get(call_id)
                if previous is not None:
                    counts[previous] -= 1
                self._outcomes[call_id] = kind

        self._groups.setdefault(boundary, Counter())[kind] += 1

    def summaries(self) -> tuple[ToolHistoryGroup, ...]:
        return tuple(
            ToolHistoryGroup(
                boundary,
                counts["tool_call"] + counts["tool_reply"] + counts["tool_rejected"],
                counts["tool_error"] + counts["tool_rejected"],
                counts["tool_cancelled"],
                counts["tool_interrupted"],
            )
            for boundary, counts in sorted(self._groups.items())
        )


async def with_tool_history_groups(
    connection: Connection, summaries: list[ToolHistorySummary]
) -> list[ToolHistorySummary]:
    if not summaries:
        return summaries
    groups = {summary.run_id.value: _ToolGroups() for summary in summaries}
    # Read only ordering metadata and tool names, never arguments or output bodies.
    async with connection.execute(
        f"""SELECT e.run_id, e.id, e.kind, e.tool_call_id,
                   CASE WHEN {TOOL_EVENTS} THEN e.text ELSE '' END AS tool_name
            FROM run_events e
            WHERE e.run_id IN (SELECT value FROM json_each(?)) AND {VISIBLE_MESSAGES}
            ORDER BY e.run_id, e.id""",
        (json.dumps(list(groups)),),
    ) as cursor:
        async for row in cursor:
            groups[row["run_id"]].record(row)
    return [
        replace(summary, groups=groups[summary.run_id.value].summaries())
        for summary in summaries
    ]

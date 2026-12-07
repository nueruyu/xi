import json
from collections import Counter
from dataclasses import replace

from aiosqlite import Connection, Row

from ...application.history import ToolHistoryGroup, ToolHistorySummary
from ._activity_grouping import (
    ACTIVITY_BOUNDARY,
    TOOL_EVENTS,
    ActivityPosition,
    read_activity_positions,
)

_OUTCOMES = {"tool_result", "tool_error", "tool_cancelled", "tool_interrupted"}


class _ToolGroups:
    def __init__(self) -> None:
        self._groups: dict[ActivityPosition, Counter[str]] = {}
        self._calls: dict[str, str] = {}
        self._outcomes: dict[str, str] = {}

    def record(self, row: Row, position: ActivityPosition) -> None:
        kind: str = row["kind"]
        if kind == "tool_progress":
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
                counts = self._groups[position]
                previous = self._outcomes.get(call_id)
                if previous is not None:
                    counts[previous] -= 1
                self._outcomes[call_id] = kind

        self._groups.setdefault(position, Counter())[kind] += 1

    def summaries(self) -> tuple[ToolHistoryGroup, ...]:
        return tuple(
            ToolHistoryGroup(
                position.id,
                position.first_event_id,
                counts["tool_call"] + counts["tool_reply"] + counts["tool_rejected"],
                counts["tool_error"] + counts["tool_rejected"],
                counts["tool_cancelled"],
                counts["tool_interrupted"],
            )
            for position, counts in sorted(
                self._groups.items(), key=lambda item: item[0].id
            )
        )


async def with_tool_history_groups(
    connection: Connection, summaries: list[ToolHistorySummary]
) -> list[ToolHistorySummary]:
    if not summaries:
        return summaries
    groups = {summary.run_id.value: _ToolGroups() for summary in summaries}
    positions = await read_activity_positions(connection, groups.keys())
    # Read only ordering metadata and tool names, never arguments or output bodies.
    async with connection.execute(
        f"""SELECT e.run_id, e.id, e.kind, e.tool_call_id, e.text AS tool_name,
                   {ACTIVITY_BOUNDARY} AS activity_boundary
            FROM run_events e
            WHERE e.run_id IN (SELECT value FROM json_each(?)) AND {TOOL_EVENTS}
            ORDER BY e.run_id, e.id""",
        (json.dumps(list(groups)),),
    ) as cursor:
        async for row in cursor:
            run_id = str(row["run_id"])
            position = positions[(run_id, int(row["activity_boundary"]))]
            groups[run_id].record(row, position)
    return [
        replace(summary, groups=groups[summary.run_id.value].summaries())
        for summary in summaries
    ]

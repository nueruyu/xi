import json
from collections import Counter
from dataclasses import replace

from sqlalchemy import case, func, select
from sqlalchemy.engine import RowMapping as Row
from sqlalchemy.ext.asyncio import AsyncConnection
from xi_db import run_events

from ...application.history import ToolHistoryGroup, ToolHistorySummary
from ._timeline_projection import TOOL_EVENT_KINDS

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
        if kind in (
            "reasoning",
            "tool_progress",
            "inference_started",
            "inference_finished",
        ):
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
    events = run_events.c
    run_ids = select(
        func.json_each(json.dumps(list(groups))).table_valued("value").c.value
    )
    statement = (
        select(
            events.run_id,
            events.id,
            events.kind,
            events.tool_call_id,
            events.activity_id,
            case((events.kind.in_(TOOL_EVENT_KINDS), events.text), else_="").label(
                "tool_name"
            ),
        )
        .where(events.run_id.in_(run_ids), events.activity_id.is_not(None))
        .order_by(events.run_id, events.id)
    )
    async with connection.stream(statement) as cursor:
        async for row in cursor.mappings():
            groups[str(row["run_id"])].record(row)
    return [
        replace(summary, groups=groups[summary.run_id.value].summaries())
        for summary in summaries
    ]

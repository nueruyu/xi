from sqlalchemy import literal, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncConnection
from xi_db import run_events

from ...application.history import (
    ACTIVITY_BOUNDARY_KINDS,
    ACTIVITY_KINDS,
    ACTIVITY_UPDATE_KINDS,
    assign_activity_id,
)
from ...domain.run import OutputId, RunId


async def _activity_id(
    connection: AsyncConnection,
    run_id: RunId,
    kind: str,
    text: str,
    call_id: str | None,
) -> int | None:
    if kind not in ACTIVITY_KINDS:
        return None
    events = run_events.c
    if kind == "inference_finished":
        # Requests are sequential within a Run. Update the start group even
        # when intervening messages have opened another display group.
        started = await connection.scalar(
            select(events.activity_id)
            .where(
                events.run_id == run_id.value,
                events.kind == "inference_started",
            )
            .order_by(events.id.desc())
            .limit(1)
        )
        return assign_activity_id(kind, inference_activity_id=started)
    if kind in ACTIVITY_UPDATE_KINDS and call_id is not None:
        original = await connection.execute(
            select(events.activity_id)
            .where(
                events.run_id == run_id.value,
                events.kind == "tool_call",
                events.tool_call_id == call_id,
                events.text == text,
            )
            .order_by(events.id.desc())
            .limit(1)
        )
        original_id = original.scalar_one_or_none()
        if original_id is not None:
            return assign_activity_id(kind, call_activity_id=int(original_id))
    latest = await connection.execute(
        select(events.activity_id, events.id)
        .where(events.run_id == run_id.value, events.activity_id.is_not(None))
        .order_by(events.activity_id.desc(), events.id)
        .limit(1)
    )
    row = latest.mappings().one_or_none()
    if row is None:
        return assign_activity_id(kind)
    if kind == "inference_started":
        return assign_activity_id(kind, latest_activity_id=int(row["activity_id"]))
    boundary = await connection.execute(
        select(events.id)
        .where(
            events.run_id == run_id.value,
            events.kind.in_(
                [
                    literal(kind, literal_execute=True)
                    for kind in ACTIVITY_BOUNDARY_KINDS
                ]
            ),
            events.id > row["id"],
        )
        .limit(1)
    )
    return assign_activity_id(
        kind,
        latest_activity_id=int(row["activity_id"]),
        boundary_after_start=boundary.scalar_one_or_none() is not None,
    )


async def append_run_event(
    connection: AsyncConnection,
    run_id: RunId,
    kind: str,
    text: str,
    detail: str | None = None,
    *,
    repository: str | None = None,
    tool_call_id: str | None = None,
    tool_execution_id: str | None = None,
    patch_lines: int | None = None,
    observed_at: str | None = None,
    ignore_conflict: bool = False,
    output_id: OutputId | None = None,
) -> bool:
    activity_id = await _activity_id(connection, run_id, kind, text, tool_call_id)
    statement = insert(run_events).values(
        run_id=run_id.value,
        kind=kind,
        text=text,
        detail=detail,
        repository=repository,
        tool_call_id=tool_call_id,
        tool_execution_id=tool_execution_id,
        patch_lines=patch_lines,
        observed_at=observed_at,
        activity_id=activity_id,
        output_id=output_id.value if output_id is not None else None,
    )
    if ignore_conflict:
        statement = statement.on_conflict_do_nothing()
    result = await connection.execute(statement)
    return result.rowcount != 0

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


async def _event_membership(
    connection: AsyncConnection,
    run_id: RunId,
    kind: str,
    text: str,
    call_id: str | None,
) -> tuple[int | None, int | None]:
    if kind not in ACTIVITY_KINDS and kind != "text":
        return None, None
    events = run_events.c
    if kind in ACTIVITY_UPDATE_KINDS and call_id is not None:
        original = (
            await connection.execute(
                select(events.activity_id, events.model_request_id)
                .where(
                    events.run_id == run_id.value,
                    events.kind == "tool_call",
                    events.tool_call_id == call_id,
                    events.text == text,
                )
                .order_by(events.id.desc())
                .limit(1)
            )
        ).mappings().first()
        if original is not None:
            return original["activity_id"], original["model_request_id"]

    request = None
    if kind != "inference_started":
        request = (
            await connection.execute(
                select(events.id, events.activity_id)
                .where(
                    events.run_id == run_id.value,
                    events.kind == "inference_started",
                )
                .order_by(events.id.desc())
                .limit(1)
            )
        ).mappings().first()
    request_id = int(request["id"]) if request is not None else None
    if kind == "text":
        return None, request_id
    if kind == "inference_finished":
        return (
            assign_activity_id(
                kind,
                inference_activity_id=request["activity_id"] if request else None,
            ),
            request_id,
        )

    latest = (
        await connection.execute(
            select(events.activity_id, events.id)
            .where(events.run_id == run_id.value, events.activity_id.is_not(None))
            .order_by(events.activity_id.desc(), events.id)
            .limit(1)
        )
    ).mappings().first()
    if latest is None:
        return assign_activity_id(kind), request_id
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
            events.id > latest["id"],
        )
        .limit(1)
    )
    return (
        assign_activity_id(
            kind,
            latest_activity_id=int(latest["activity_id"]),
            boundary_after_start=boundary.scalar_one_or_none() is not None,
        ),
        request_id,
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
    activity_id, request_id = await _event_membership(
        connection, run_id, kind, text, tool_call_id
    )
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
        model_request_id=request_id,
        output_id=output_id.value if output_id is not None else None,
    )
    if kind == "inference_started":
        # A request's identity is its durable start event, not its Activity.
        event_id = await connection.scalar(statement.returning(run_events.c.id))
        await connection.execute(
            run_events.update()
            .where(run_events.c.id == event_id)
            .values(model_request_id=event_id)
        )
        return True
    if ignore_conflict:
        statement = statement.on_conflict_do_nothing()
    result = await connection.execute(statement)
    return result.rowcount != 0

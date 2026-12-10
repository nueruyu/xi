from collections.abc import Mapping, Sequence

from sqlalchemy import Integer, func, literal_column, select
from sqlalchemy.engine import RowMapping as Row
from sqlalchemy.ext.asyncio import AsyncConnection
from xi_db import instructions, run_events, run_follow_ups, runs, sessions

from ...domain.session import SessionId

run_rowid = literal_column("runs.rowid", Integer)
follow_up_rowid = literal_column("run_follow_ups.rowid", Integer)


async def fetch_rows(
    connection: AsyncConnection,
    statement: str,
    parameters: tuple[object, ...] | Mapping[str, object] = (),
) -> Sequence[Row]:
    return (
        (await connection.exec_driver_sql(statement, parameters or None))
        .mappings()
        .all()
    )


async def session_exists(connection: AsyncConnection, session_id: SessionId) -> bool:
    return (
        await connection.scalar(
            select(sessions.c.id).where(sessions.c.id == session_id.value)
        )
    ) is not None


async def session_event_cursor(connection: AsyncConnection, session_id: str) -> int:
    # One indexed max per run, rather than visiting every event in the session.
    last_event = select(func.max(run_events.c.id)).where(
        run_events.c.run_id == runs.c.id
    )
    result = await connection.execute(
        select(func.coalesce(func.max(last_event.scalar_subquery()), 0))
        .select_from(runs)
        .where(runs.c.session_id == session_id)
    )
    return int(result.scalar_one())


instruction_columns = (
    instructions.c.id.label("instruction_id"),
    instructions.c.prompt,
    instructions.c.created_at.label("instruction_created_at"),
)

run_details = select(runs, *instruction_columns).join(
    instructions, instructions.c.id == runs.c.initial_instruction_id
)

run_inputs = select(*instruction_columns, run_follow_ups.c.delivered).join_from(
    run_follow_ups, instructions, instructions.c.id == run_follow_ups.c.instruction_id
)

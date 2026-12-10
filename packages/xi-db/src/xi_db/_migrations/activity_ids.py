from aiosqlite import Connection

from .._legacy_activity_grouping import (
    ACTIVITY_ID_TRIGGER,
    ACTIVITY_ID_TRIGGER_NAME,
    ACTIVITY_KINDS,
    assign_activity_id_sql,
)
from .._schema import ACTIVITY_INDEXES
from ._columns import column_names

_BACKFILL_BATCH_SIZE = 512


async def migrate_activity_ids(connection: Connection) -> None:
    # The trigger and backfill are installed atomically. Its presence means
    # all existing events have already been projected, including older tools.
    installed = await connection.execute_fetchall(
        "SELECT name FROM sqlite_master WHERE type = 'trigger' AND name = ?",
        (ACTIVITY_ID_TRIGGER_NAME,),
    )
    if installed:
        return

    await connection.execute("BEGIN IMMEDIATE")
    try:
        if "activity_id" not in await column_names(connection, "run_events"):
            await connection.execute(
                "ALTER TABLE run_events ADD COLUMN activity_id INTEGER"
            )
        for index in ACTIVITY_INDEXES:
            await connection.execute(index)
        await connection.execute("DROP INDEX IF EXISTS activity_events_by_run")
        async with connection.execute(
            f"""SELECT id FROM run_events WHERE kind IN {ACTIVITY_KINDS}
                AND activity_id IS NULL ORDER BY id"""
        ) as cursor:
            while rows := await cursor.fetchmany(_BACKFILL_BATCH_SIZE):
                await connection.executemany(
                    assign_activity_id_sql("?"), [(row["id"],) for row in rows]
                )
        await connection.execute(ACTIVITY_ID_TRIGGER)
        await connection.commit()
    except BaseException:
        await connection.rollback()
        raise

from alembic.operations import Operations
from sqlalchemy import Column, Integer, bindparam, column, select, table, text
from sqlalchemy.engine import Connection

from .._legacy_activity_grouping import (
    ACTIVITY_ID_TRIGGER,
    ACTIVITY_ID_TRIGGER_NAME,
    ACTIVITY_KINDS,
    assign_activity_id_sql,
)
from .._schema import create_activity_indexes
from ._columns import column_names

_BACKFILL_BATCH_SIZE = 512


def migrate_activity_ids(connection: Connection, ops: Operations) -> None:
    # The trigger and backfill are installed atomically. Its presence means
    # all existing events have already been projected, including older tools.
    catalog = table("sqlite_master", column("type"), column("name"))
    if connection.scalar(
        select(catalog.c.name).where(
            catalog.c.type == "trigger", catalog.c.name == ACTIVITY_ID_TRIGGER_NAME
        )
    ):
        return

    connection.exec_driver_sql("BEGIN IMMEDIATE")
    try:
        if "activity_id" not in column_names(connection, "run_events"):
            ops.add_column("run_events", Column("activity_id", Integer))
        create_activity_indexes(ops)
        ops.drop_index("activity_events_by_run", if_exists=True)
        events = table(
            "run_events", column("id", Integer), column("activity_id", Integer)
        )
        candidates = (
            select(events.c.id)
            .where(text(f"kind IN {ACTIVITY_KINDS}"), events.c.activity_id.is_(None))
            .order_by(events.c.id)
        )
        # Reuse the SQLite trigger's sequential assignment so the historical
        # backfill and live inserts have exactly the same grouping rules.
        assign = text(assign_activity_id_sql(":event_id")).bindparams(
            bindparam("event_id", type_=Integer)
        )
        with connection.execute(
            candidates, execution_options={"yield_per": _BACKFILL_BATCH_SIZE}
        ) as rows:
            for batch in rows.scalars().partitions(_BACKFILL_BATCH_SIZE):
                connection.execute(assign, [{"event_id": id_} for id_ in batch])
        connection.exec_driver_sql(ACTIVITY_ID_TRIGGER)
        connection.commit()
    except BaseException:
        connection.rollback()
        raise

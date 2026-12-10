from alembic.operations import Operations
from sqlalchemy import Column, Text
from sqlalchemy.engine import Connection

from ._columns import column_names


def migrate_run_summaries(connection: Connection, ops: Operations) -> None:
    columns = column_names(connection, "runs")
    for name in ("summary_title", "summary"):
        if name not in columns:
            ops.add_column("runs", Column(name, Text))

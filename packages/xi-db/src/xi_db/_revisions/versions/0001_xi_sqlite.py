"""Create the SQLite schema supported before revision tracking."""

import sqlite3

from alembic import op
from xi_db._legacy_activity_grouping import ACTIVITY_ID_TRIGGER
from xi_db._legacy_activity_projection import activity_projection
from xi_db._schema import (
    ACTIVITY_INDEXES,
    EVENT_INDEXES,
    INFERENCE_USAGE_TABLE,
    RUN_METRICS_TABLE,
    TABLES,
)

revision = "0001_xi_sqlite"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    script = "\n".join(
        (
            TABLES,
            EVENT_INDEXES,
            *(f"{statement};" for statement in ACTIVITY_INDEXES),
            f"{INFERENCE_USAGE_TABLE};",
            f"{RUN_METRICS_TABLE};",
            f"{ACTIVITY_ID_TRIGGER};",
            activity_projection,
        )
    )
    # Unlike executescript(), individual statements do not implicitly commit
    # the transaction containing the schema and its Alembic revision.
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            op.get_bind().exec_driver_sql(statement)
            statement = ""
    if statement.strip():
        raise RuntimeError("Incomplete baseline SQL.")


def downgrade() -> None:
    raise NotImplementedError("The pre-Alembic schema is the Xi migration baseline.")

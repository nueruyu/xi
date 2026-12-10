"""Create the SQLite schema supported before revision tracking."""

from alembic import op
from alembic.operations import Operations
from xi_db._legacy_activity_grouping import ACTIVITY_ID_TRIGGER
from xi_db._legacy_activity_projection import create_activity_projection
from xi_db._schema import (
    create_activity_indexes,
    create_inference_usage,
    create_run_metrics,
    create_tool_indexes,
    create_workbench,
)

revision = "0001_xi_sqlite"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    operations = Operations(op.get_context())
    create_workbench(operations)
    create_tool_indexes(operations)
    create_activity_indexes(operations)
    create_inference_usage(operations)
    create_run_metrics(operations)
    connection = op.get_bind()
    connection.exec_driver_sql(ACTIVITY_ID_TRIGGER)
    create_activity_projection(connection)


def downgrade() -> None:
    raise NotImplementedError("The pre-Alembic schema is the Xi migration baseline.")

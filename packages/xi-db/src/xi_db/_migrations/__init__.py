from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.engine import Connection

from .._legacy_activity_projection import create_activity_projection
from .._schema import create_tool_indexes, create_workbench
from .activity_ids import migrate_activity_ids
from .environment_policy import migrate_environment_policies
from .inference_usage import migrate_inference_usage
from .run_summaries import migrate_run_summaries
from .runs import migrate_run_history, migrate_run_instructions
from .session_activity import migrate_session_activity
from .tool_executions import migrate_run_events


def initialize_schema(connection: Connection) -> None:
    ops = Operations(MigrationContext.configure(connection))
    moved_instructions = migrate_run_instructions(connection, ops)
    create_workbench(ops)
    ops.drop_index("one_running_run_per_session", if_exists=True)
    migrate_run_events(connection, ops)
    create_tool_indexes(ops)
    migrate_activity_ids(connection, ops)
    migrate_environment_policies(connection, ops)
    migrate_run_history(connection, ops, moved_instructions=moved_instructions)
    migrate_run_summaries(connection, ops)
    migrate_inference_usage(connection, ops)
    migrate_session_activity(connection, ops)
    create_activity_projection(connection)

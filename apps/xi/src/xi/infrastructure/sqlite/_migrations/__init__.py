from aiosqlite import Connection

from .._activity_projection import activity_projection
from .._schema import EVENT_INDEXES, SESSION_SUMMARY_INPUT_PROJECTION, TABLES
from .activity_ids import migrate_activity_ids
from .environment_policy import migrate_environment_policies
from .inference_usage import migrate_inference_usage
from .run_summaries import migrate_run_summaries
from .runs import migrate_run_history, migrate_run_instructions
from .session_activity import migrate_session_activity
from .session_summaries import migrate_session_summaries
from .tool_executions import migrate_run_events


async def initialize_schema(connection: Connection) -> None:
    moved_instructions = await migrate_run_instructions(connection)
    await connection.executescript(TABLES)
    await connection.execute("DROP INDEX IF EXISTS one_running_run_per_session")
    await migrate_run_events(connection)
    await connection.executescript(EVENT_INDEXES)
    await migrate_activity_ids(connection)
    await migrate_environment_policies(connection)
    await migrate_run_history(connection, moved_instructions=moved_instructions)
    await migrate_run_summaries(connection)
    await migrate_inference_usage(connection)
    await migrate_session_activity(connection)
    await connection.execute("BEGIN IMMEDIATE")
    await migrate_session_summaries(connection)
    await connection.commit()
    await connection.executescript(
        activity_projection + SESSION_SUMMARY_INPUT_PROJECTION
    )

from aiosqlite import Connection
from pydantic import TypeAdapter

from ....application.run import ModelUsage
from .._schema import RUN_SUMMARY_USAGE_TABLE
from ._columns import column_names


async def migrate_run_summaries(connection: Connection) -> None:
    columns = await column_names(connection, "runs")
    for name in ("summary_title", "summary"):
        if name not in columns:
            await connection.execute(f"ALTER TABLE runs ADD COLUMN {name} TEXT")

    if not await column_names(connection, "run_summary_usage"):
        # Existing summaries predate metering. Their cost cannot be reconstructed.
        unknown = (
            TypeAdapter(ModelUsage)
            .dump_json(ModelUsage(0, 0, 0, 0, 0, 0, 0, None))
            .decode()
        )
        await connection.execute("BEGIN")
        try:
            await connection.execute(RUN_SUMMARY_USAGE_TABLE)
            await connection.execute(
                """INSERT OR IGNORE INTO run_summary_usage (run_id, inference_id, summary)
                   SELECT id, 'legacy', ? FROM runs WHERE summary IS NOT NULL""",
                (unknown,),
            )
            await connection.commit()
        except BaseException:
            await connection.rollback()
            raise

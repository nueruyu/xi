from aiosqlite import Connection

from ._columns import column_names


async def migrate_run_summaries(connection: Connection) -> None:
    columns = await column_names(connection, "runs")
    for name in ("summary_title", "summary"):
        if name not in columns:
            await connection.execute(f"ALTER TABLE runs ADD COLUMN {name} TEXT")

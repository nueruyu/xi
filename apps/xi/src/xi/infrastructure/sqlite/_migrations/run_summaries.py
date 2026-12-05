from aiosqlite import Connection

from ._columns import column_names


async def migrate_run_summaries(connection: Connection) -> None:
    if "summary" not in await column_names(connection, "runs"):
        await connection.execute("ALTER TABLE runs ADD COLUMN summary TEXT")

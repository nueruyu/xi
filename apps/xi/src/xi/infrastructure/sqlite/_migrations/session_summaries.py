from aiosqlite import Connection

from .._schema import SESSION_SUMMARY_TABLES
from ._columns import column_names


async def migrate_session_summaries(connection: Connection) -> None:
    needs_backfill = not await column_names(connection, "session_summary_inputs")
    async with connection.execute("PRAGMA table_info(sessions)") as cursor:
        columns = await cursor.fetchall()
    if any(column["name"] == "title" and column["notnull"] for column in columns):
        await connection.execute("DROP TRIGGER IF EXISTS session_metadata_updated")
        await connection.execute(
            "ALTER TABLE sessions RENAME COLUMN title TO legacy_title"
        )
        await connection.execute("ALTER TABLE sessions ADD COLUMN title TEXT")
        # The legacy default and a manually entered identical value cannot be distinguished.
        await connection.execute("UPDATE sessions SET title = legacy_title")
        await connection.execute("ALTER TABLE sessions DROP COLUMN legacy_title")

    for statement in SESSION_SUMMARY_TABLES:
        await connection.execute(statement)
    if needs_backfill:
        await connection.execute(
            """INSERT INTO session_summary_inputs (session_id, run_id)
               SELECT session_id, id FROM runs
               WHERE summary_title IS NOT NULL AND summary IS NOT NULL ORDER BY rowid"""
        )

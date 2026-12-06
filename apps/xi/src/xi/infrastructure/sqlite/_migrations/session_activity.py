from aiosqlite import Connection

from ._columns import column_names


async def migrate_session_activity(connection: Connection) -> None:
    if "updated_at" not in await column_names(connection, "sessions"):
        await connection.execute("ALTER TABLE sessions ADD COLUMN updated_at TEXT")
    await connection.execute(
        """UPDATE sessions AS s
           SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ',
               max(julianday(s.created_at),
                   coalesce((SELECT max(julianday(r.created_at))
                             FROM runs r WHERE r.session_id = s.id), 0),
                   coalesce((SELECT max(julianday(e.observed_at))
                             FROM run_events e JOIN runs r ON r.id = e.run_id
                             WHERE r.session_id = s.id), 0)))
           WHERE s.updated_at IS NULL"""
    )

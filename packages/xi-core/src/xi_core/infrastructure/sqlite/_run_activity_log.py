from ...application.sessions import RunActivityLog, RunEvent
from ._database import SqliteDatabase


class SqliteRunActivityLog(RunActivityLog):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def append(self, event: RunEvent) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                """INSERT INTO run_events (run_id, kind, text, detail, repository)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    event.run_id.value,
                    event.kind,
                    event.text,
                    event.detail,
                    event.repository,
                ),
            )

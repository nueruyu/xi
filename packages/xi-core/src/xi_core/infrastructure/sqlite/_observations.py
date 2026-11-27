from ...application.run import RunObservation
from ._database import SqliteDatabase


async def record_observation(db: SqliteDatabase, observation: RunObservation) -> None:
    async with db.write_connection() as connection:
        await connection.execute(
            """INSERT INTO run_events (run_id, kind, text, detail, repository)
               VALUES (?, ?, ?, ?, ?)""",
            (
                observation.run_id.value,
                observation.kind,
                observation.text,
                observation.detail,
                observation.repository,
            ),
        )

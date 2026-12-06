import json

from ...domain.session import Session, SessionId, SessionRepository
from ._database import SqliteDatabase
from ._rows import repository_slugs, session_from_row


class SqliteSessions(SessionRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def get(self, session_id: SessionId) -> Session | None:
        async with self._db.connection() as connection:
            async with connection.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id.value,)
            ) as cursor:
                row = await cursor.fetchone()
                return None if row is None else session_from_row(row)

    async def add(self, session: Session) -> None:
        spec = session.environment
        async with self._db.write_connection() as connection:
            await connection.execute(
                """INSERT INTO sessions (
                    id, environment_id, name, image, repositories, title, created_at, deleting, active_run_id, environment_policy, session_policy, default_https_hosts, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session.id.value,
                    session.environment_id.value,
                    spec.name,
                    spec.image,
                    repository_slugs(spec),
                    session.title,
                    session.created_at,
                    session.deleting,
                    None
                    if session.active_run_id is None
                    else session.active_run_id.value,
                    spec.policy,
                    session.policy,
                    json.dumps(spec.default_https_hosts),
                    session.created_at,
                ),
            )

    async def save(self, session: Session) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                "UPDATE sessions SET title = ?, deleting = ?, active_run_id = ?, session_policy = ? WHERE id = ?",
                (
                    session.title,
                    session.deleting,
                    None
                    if session.active_run_id is None
                    else session.active_run_id.value,
                    session.policy,
                    session.id.value,
                ),
            )

    async def delete(self, session_id: SessionId) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                "DELETE FROM sessions WHERE id = ?", (session_id.value,)
            )

import json
from dataclasses import asdict

from sqlalchemy import delete, insert, select, update
from xi_db import runs, sessions

from ...domain.run import RunId
from ...domain.session import Session, SessionId, SessionRepository
from ._database import SqliteDatabase
from ._rows import repository_slugs, session_from_row


def _editable_values(session: Session) -> dict[str, str | bool | None]:
    return {
        "title": session.title,
        "deleting": session.deleting,
        "active_run_id": session.active_run_id.value if session.active_run_id else None,
        "session_policy": session.policy,
        "managed_targets": json.dumps(
            [asdict(target) for target in (session.managed_targets or ())]
        ),
        "updated_at": session.updated_at,
    }


class SqliteSessionRepository(SessionRepository):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def get(self, session_id: SessionId) -> Session | None:
        async with self._db.connection() as connection:
            result = await connection.execute(
                select(sessions).where(sessions.c.id == session_id.value)
            )
            row = result.mappings().one_or_none()
            return None if row is None else session_from_row(row)

    async def get_for_run(self, run_id: RunId) -> Session | None:
        async with self._db.connection() as connection:
            result = await connection.execute(
                select(sessions)
                .join(runs, runs.c.session_id == sessions.c.id)
                .where(runs.c.id == run_id.value)
            )
            row = result.mappings().one_or_none()
            return None if row is None else session_from_row(row)

    async def add(self, session: Session) -> None:
        spec = session.environment
        async with self._db.write_connection() as connection:
            await connection.execute(
                insert(sessions).values(
                    id=session.id.value,
                    environment_id=session.environment_id.value,
                    name=spec.name,
                    image=spec.image,
                    repositories=repository_slugs(spec),
                    created_at=session.created_at,
                    environment_policy=spec.policy,
                    default_https_hosts=json.dumps(spec.default_https_hosts),
                    **_editable_values(session),
                )
            )

    async def save(self, session: Session) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                update(sessions)
                .where(sessions.c.id == session.id.value)
                .values(**_editable_values(session))
            )

    async def delete(self, session_id: SessionId) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                delete(sessions).where(sessions.c.id == session_id.value)
            )

from ...application.history import publication_history
from ...domain.publication import PublishedEffect, PublishedPullRequest
from ._database import SqliteDatabase
from ._run_events import append_run_event, record_run_activity


async def record_publication(db: SqliteDatabase, effect: PublishedEffect) -> None:
    pull_request = isinstance(effect, PublishedPullRequest)
    async with db.write_connection() as connection:
        await connection.exec_driver_sql(
            """INSERT INTO run_publications
               (run_id, action, repository, branch, commit_sha, pull_request_url, title)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                effect.run_id.value,
                "pull_request" if pull_request else "push",
                effect.target.repository,
                effect.target.branch,
                effect.commit,
                effect.url if pull_request else None,
                effect.title if pull_request else None,
            ),
        )
        kind, text, detail = publication_history(effect)
        await append_run_event(
            connection,
            effect.run_id,
            kind,
            text,
            detail,
            repository=effect.target.repository,
        )
        await record_run_activity(db, effect.run_id)

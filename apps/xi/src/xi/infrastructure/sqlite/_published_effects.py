from xi_db import run_publications

from ...domain.publication import PublishedEffect, PublishedPullRequest
from ._database import SqliteDatabase


async def record_publication(db: SqliteDatabase, effect: PublishedEffect) -> None:
    pull_request = isinstance(effect, PublishedPullRequest)
    async with db.write_connection() as connection:
        await connection.execute(
            run_publications.insert().values(
                run_id=effect.run_id.value,
                action="pull_request" if pull_request else "push",
                repository=effect.target.repository,
                branch=effect.target.branch,
                commit_sha=effect.commit,
                pull_request_url=effect.url if pull_request else None,
                title=effect.title if pull_request else None,
            )
        )

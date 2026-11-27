from ...application.run import PublicationResults
from ...domain.run import PublicationResult
from ._database import SqliteDatabase


class SqlitePublicationResults(PublicationResults):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def record(self, result: PublicationResult) -> None:
        async with self._db.write_connection() as connection:
            await connection.execute(
                """INSERT INTO run_publications
                   (run_id, action, repository, branch, commit_sha, pull_request_url, title)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    result.run_id.value,
                    result.scope.action,
                    result.scope.repository,
                    result.scope.branch,
                    result.commit,
                    result.pull_request_url,
                    result.title,
                ),
            )

from ...application import HistoryRecorder
from ...domain.run import OutputId, RunId
from ._database import SqliteDatabase
from ._run_events import append_run_event


class SqliteHistoryRecorder(HistoryRecorder):
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    async def record(
        self,
        run_id: RunId,
        kind: str,
        text: str,
        detail: str | None = None,
        *,
        repository: str | None = None,
        output_id: OutputId | None = None,
        final_output_ids: tuple[OutputId, ...] | None = None,
    ) -> None:
        async with self._db.write_connection() as connection:
            await append_run_event(
                connection,
                run_id,
                kind,
                text,
                detail,
                repository=repository,
                output_id=output_id,
                final_output_ids=final_output_ids,
            )

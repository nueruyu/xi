from ...application.history import HistoryPage, RunHistoryQueryService
from ...domain.run import RunId
from ...domain.session import SessionId
from ._run_history import SqliteRunHistory


class SqliteRunHistoryQueryService(RunHistoryQueryService):
    def __init__(self, history: SqliteRunHistory) -> None:
        self._history = history

    async def read(
        self,
        session_id: SessionId,
        run_id: RunId,
        cursor: str | None,
        limit: int,
    ) -> HistoryPage:
        return await self._history.read(session_id, run_id, cursor, limit)

    async def search(
        self,
        session_id: SessionId,
        query: str,
        run_id: RunId | None,
        tool: str | None,
        kind: str | None,
        cursor: str | None,
        limit: int,
    ) -> HistoryPage:
        return await self._history.search(
            session_id, query, run_id, tool, kind, cursor, limit
        )

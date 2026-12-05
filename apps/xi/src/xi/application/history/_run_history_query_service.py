from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from ...domain.run import RunId
from ...domain.session import SessionId
from ._raw_history import MAX_HISTORY_PAGE_ITEMS, HistoryEntry, HistoryPage


class RunHistoryQueryService(ABC):
    @abstractmethod
    async def read(
        self,
        session_id: SessionId,
        run_id: RunId,
        cursor: str | None,
        limit: int,
    ) -> HistoryPage: ...

    async def records(
        self, session_id: SessionId, run_id: RunId
    ) -> AsyncIterator[HistoryEntry]:
        cursor = None
        while True:
            page = await self.read(session_id, run_id, cursor, MAX_HISTORY_PAGE_ITEMS)
            for entry in page.entries:
                yield entry
            if page.next_cursor is None:
                return
            if page.next_cursor == cursor:
                raise RuntimeError("History pagination did not advance.")
            cursor = page.next_cursor

    @abstractmethod
    async def search(
        self,
        session_id: SessionId,
        query: str,
        run_id: RunId | None,
        tool: str | None,
        kind: str | None,
        cursor: str | None,
        limit: int,
    ) -> HistoryPage: ...

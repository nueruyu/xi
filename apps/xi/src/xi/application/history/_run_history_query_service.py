from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionId
from ._raw_history import HistoryPage


class RunHistoryQueryService(ABC):
    @abstractmethod
    async def read(
        self,
        session_id: SessionId,
        run_id: RunId,
        cursor: str | None,
        limit: int,
    ) -> HistoryPage: ...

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

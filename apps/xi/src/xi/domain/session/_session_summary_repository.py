from abc import ABC, abstractmethod

from .._ids import RunId, SessionId
from ._session_summary import SessionSummaryCheckpoint


class SessionSummaryRepository(ABC):
    @abstractmethod
    async def update_title(self, session_id: SessionId, title: str) -> None: ...

    @abstractmethod
    async def checkpoint(
        self, session_id: SessionId
    ) -> SessionSummaryCheckpoint | None: ...

    @abstractmethod
    async def pending_run(self, session_id: SessionId) -> RunId | None: ...

    @abstractmethod
    async def pending_sessions(self) -> dict[SessionId, RunId]: ...

    @abstractmethod
    async def advance(
        self,
        session_id: SessionId,
        run_id: RunId,
        content: str,
        *,
        after: RunId | None,
    ) -> None: ...

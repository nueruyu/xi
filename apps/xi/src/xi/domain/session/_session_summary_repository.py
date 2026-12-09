from abc import ABC, abstractmethod

from .._ids import RunId, SessionId
from ._session_summary import SessionSummaryCheckpoint, SessionSummaryInput


class SessionSummaryRepository(ABC):
    @abstractmethod
    async def checkpoint(
        self, session_id: SessionId
    ) -> SessionSummaryCheckpoint | None: ...

    @abstractmethod
    async def next_input(self, session_id: SessionId) -> SessionSummaryInput | None: ...

    @abstractmethod
    async def pending_sessions(self) -> dict[SessionId, RunId]: ...

    @abstractmethod
    async def advance(
        self,
        session_id: SessionId,
        checkpoint: SessionSummaryCheckpoint,
        *,
        after: RunId | None,
    ) -> None: ...

from abc import ABC, abstractmethod

from ...domain.session import SessionId
from ._view import SessionDetail, SessionTimelineEntry, SessionView


class SessionQueryService(ABC):
    @abstractmethod
    async def list_sessions(self) -> list[SessionView]: ...

    @abstractmethod
    async def detail(self, session_id: SessionId) -> SessionDetail | None: ...

    @abstractmethod
    async def timeline_after(
        self, session_id: SessionId, cursor: int
    ) -> list[SessionTimelineEntry] | None:
        """Return None for a missing session, not for an empty page."""

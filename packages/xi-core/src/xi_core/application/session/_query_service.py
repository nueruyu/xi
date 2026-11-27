from abc import ABC, abstractmethod

from ...domain.session import SessionId
from ..run import RunView
from ._view import SessionDetail, SessionListItem, SessionTimelineEntry


class SessionQueryService(ABC):
    @abstractmethod
    async def list_sessions(self) -> list[SessionListItem]: ...

    @abstractmethod
    async def detail(
        self, session_id: SessionId, *, defer_patches: bool = False
    ) -> SessionDetail | None: ...

    @abstractmethod
    async def patch(self, session_id: SessionId, event_id: int) -> str | None: ...

    @abstractmethod
    async def runs(self, session_id: SessionId) -> tuple[RunView, ...] | None: ...

    @abstractmethod
    async def timeline_after(
        self, session_id: SessionId, cursor: int, *, defer_patches: bool = False
    ) -> list[SessionTimelineEntry] | None:
        """Return None for a missing session, not for an empty page."""

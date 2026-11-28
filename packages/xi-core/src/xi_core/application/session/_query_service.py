from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionId
from ..run import RunView
from ._view import SessionDetail, SessionListItem, SessionTimelineEntry


class SessionQueryService(ABC):
    @abstractmethod
    async def list_sessions(self) -> list[SessionListItem]: ...

    @abstractmethod
    async def detail(
        self,
        session_id: SessionId,
        *,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        include_events: bool = True,
        run_previews: bool = False,
        defer_old_tools: bool = False,
        defer_old_instructions: bool = False,
        message_window: int | None = None,
    ) -> SessionDetail | None: ...

    @abstractmethod
    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None: ...

    @abstractmethod
    async def run_history(
        self,
        session_id: SessionId,
        run_id: RunId | None,
        cursor: int = 0,
        page_size: int | None = None,
        *,
        summarize_patches: bool = False,
    ) -> SessionDetail | None: ...

    @abstractmethod
    async def instruction_text(
        self,
        session_id: SessionId,
        ids: list[str],
        characters_only: bool,
        *,
        bucketed: bool = False,
    ) -> dict[str, str | None]: ...

    @abstractmethod
    async def message_bodies(
        self, session_id: SessionId, ids: list[int]
    ) -> dict[int, str]: ...

    @abstractmethod
    async def message_characters(
        self, session_id: SessionId, ids: list[int], *, bucketed: bool = False
    ) -> dict[int, str | None]: ...

    @abstractmethod
    async def event(
        self, session_id: SessionId, event_id: int
    ) -> SessionTimelineEntry | None: ...

    @abstractmethod
    async def patch(self, session_id: SessionId, event_id: int) -> str | None: ...

    @abstractmethod
    async def runs(
        self, session_id: SessionId, after: int | None = None
    ) -> tuple[RunView, ...] | None: ...

    @abstractmethod
    async def timeline_after(
        self,
        session_id: SessionId,
        cursor: int,
        *,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        run_id: RunId | None = None,
        through: int | None = None,
        tools_only: bool = False,
        summarize_patches: bool = False,
    ) -> list[SessionTimelineEntry] | None:
        """Return None for a missing session, not for an empty page."""

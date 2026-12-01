from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionId
from ._view import RunHistoryPage, SessionTimelineEntry


class HistoryQueryService(ABC):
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

    @abstractmethod
    async def read_run_history_page(
        self,
        session_id: SessionId,
        run_ids: tuple[RunId, ...],
        after: int,
        *,
        defer_patch_inputs: bool = False,
    ) -> RunHistoryPage | None: ...

from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionId
from ._view import (
    ConversationPageRequest,
    ConversationSnapshot,
    RunHistory,
    SessionHistory,
    SessionHistoryIndex,
    SessionListItem,
    SessionRunIndex,
)


class SessionQueryService(ABC):
    @abstractmethod
    async def list_sessions(self) -> list[SessionListItem]: ...

    @abstractmethod
    async def full_history(self, session_id: SessionId) -> SessionHistory | None: ...

    @abstractmethod
    async def conversation_page(
        self, session_id: SessionId, page: ConversationPageRequest
    ) -> ConversationSnapshot | None: ...

    @abstractmethod
    async def search_index(
        self, session_id: SessionId
    ) -> SessionHistoryIndex | None: ...

    @abstractmethod
    async def changes_index(
        self, session_id: SessionId
    ) -> SessionHistoryIndex | None: ...

    @abstractmethod
    async def run_index(self, session_id: SessionId) -> SessionRunIndex | None: ...

    @abstractmethod
    async def run_history(
        self,
        session_id: SessionId,
        run_id: RunId | None,
        cursor: int = 0,
        page_size: int = 64,
        *,
        summarize_patches: bool = False,
    ) -> RunHistory | None: ...

from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionId
from ._view import ConversationPageRequest, SessionDetail, SessionListItem


class SessionQueryService(ABC):
    @abstractmethod
    async def list_sessions(self) -> list[SessionListItem]: ...

    @abstractmethod
    async def full_history(self, session_id: SessionId) -> SessionDetail | None: ...

    @abstractmethod
    async def conversation_page(
        self, session_id: SessionId, page: ConversationPageRequest
    ) -> SessionDetail | None: ...

    @abstractmethod
    async def search_index(self, session_id: SessionId) -> SessionDetail | None: ...

    @abstractmethod
    async def changes_index(self, session_id: SessionId) -> SessionDetail | None: ...

    @abstractmethod
    async def run_index(self, session_id: SessionId) -> SessionDetail | None: ...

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

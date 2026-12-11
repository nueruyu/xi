from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionId
from ._view import (
    RunEventPage,
    RunList,
    RunPage,
    RunPageRequest,
    SearchableMessages,
    SessionChanges,
    SessionHistory,
    SessionListItem,
)


class SessionQueryService(ABC):
    @abstractmethod
    async def list_sessions(self) -> list[SessionListItem]: ...

    @abstractmethod
    async def full_history(self, session_id: SessionId) -> SessionHistory | None: ...

    @abstractmethod
    async def run_page(
        self, session_id: SessionId, page: RunPageRequest
    ) -> RunPage | None: ...

    @abstractmethod
    async def searchable_messages(
        self, session_id: SessionId
    ) -> SearchableMessages | None: ...

    @abstractmethod
    async def session_changes(self, session_id: SessionId) -> SessionChanges | None: ...

    @abstractmethod
    async def run_list(self, session_id: SessionId) -> RunList | None: ...

    @abstractmethod
    async def run_event_page(
        self,
        session_id: SessionId,
        run_id: RunId | None,
        cursor: int = 0,
        page_size: int = 64,
        *,
        summarize_patches: bool = False,
    ) -> RunEventPage | None: ...

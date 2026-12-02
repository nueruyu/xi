from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionId
from ._view import ConversationPageRequest, SessionDetail, SessionListItem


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
        changes_index: bool = False,
        defer_old_tools: bool = False,
        defer_old_instructions: bool = False,
        limit_activity: bool = False,
        message_window: int | None = None,
        page: ConversationPageRequest | None = None,
    ) -> SessionDetail | None: ...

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

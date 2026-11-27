from abc import ABC, abstractmethod

from ...domain.session import SessionId


class WorkspaceRemoval(ABC):
    @abstractmethod
    async def delete(self, session_id: SessionId) -> None: ...


class ModelHistoryRemoval(ABC):
    @abstractmethod
    async def delete(self, session_id: SessionId) -> None: ...

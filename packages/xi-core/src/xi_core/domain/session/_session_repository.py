from abc import ABC, abstractmethod

from .._ids import SessionId
from ._session import Session


class SessionRepository(ABC):
    @abstractmethod
    async def get(self, session_id: SessionId) -> Session | None: ...
    @abstractmethod
    async def add(self, session: Session) -> None: ...
    @abstractmethod
    async def save(self, session: Session) -> None: ...
    @abstractmethod
    async def delete(self, session_id: SessionId) -> None: ...

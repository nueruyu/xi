from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.run import Run
from ...domain.session import Session, SessionId
from ..run import ActivityEntry


@dataclass(frozen=True, slots=True)
class SessionDetailQueryResult:
    session: Session
    runs: list[Run]
    events: list[ActivityEntry]


class SessionQueries(ABC):
    @abstractmethod
    async def list_sessions(self) -> list[Session]: ...
    @abstractmethod
    async def detail(
        self, session_id: SessionId
    ) -> SessionDetailQueryResult | None: ...
    @abstractmethod
    async def events_after(
        self, session_id: SessionId, cursor: int
    ) -> list[ActivityEntry]: ...

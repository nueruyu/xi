from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.session import Run, RunEvent, Session


@dataclass(frozen=True, slots=True)
class SessionDetailQueryResult:
    session: Session
    runs: list[Run]
    events: list[RunEvent]


class SessionQueries(ABC):
    @abstractmethod
    async def list_sessions(self) -> list[Session]: ...
    @abstractmethod
    async def detail(self, session_id: str) -> SessionDetailQueryResult | None: ...
    @abstractmethod
    async def events_after(self, session_id: str, cursor: int) -> list[RunEvent]: ...

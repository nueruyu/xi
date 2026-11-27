from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.session import Publication, RunId, RunStatus, Session, SessionId
from ._activity import RunEvent


@dataclass(frozen=True, slots=True)
class RunSummary:
    id: RunId
    prompt: str
    publication: Publication
    status: RunStatus
    created_at: str


@dataclass(frozen=True, slots=True)
class SessionDetailQueryResult:
    session: Session
    runs: list[RunSummary]
    events: list[RunEvent]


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
    ) -> list[RunEvent]: ...

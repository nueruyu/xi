from dataclasses import dataclass
from typing import Protocol

from ...domain.session import Run, RunEvent, Session


@dataclass(frozen=True, slots=True)
class SessionDetailQueryResult:
    session: Session
    runs: list[Run]
    events: list[RunEvent]


class SessionQueries(Protocol):
    async def list_sessions(self) -> list[Session]: ...
    async def detail(self, session_id: str) -> SessionDetailQueryResult | None: ...
    async def events_after(self, session_id: str, cursor: int) -> list[RunEvent]: ...

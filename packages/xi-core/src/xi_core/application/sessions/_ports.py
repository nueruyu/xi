from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

from ...domain.session import Run, RunEvent, Session

RecordEvent = Callable[[RunEvent], Awaitable[None]]


class CodingAgent(ABC):
    @abstractmethod
    async def run(
        self,
        session: Session,
        run: Run,
        previous_run_ids: list[str],
        record: RecordEvent,
    ) -> str: ...

    @abstractmethod
    async def delete_history(self, conversation_id: str) -> None: ...


class SessionWorkspaces(ABC):
    @abstractmethod
    async def delete(self, session: Session) -> None: ...

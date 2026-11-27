from collections.abc import Awaitable, Callable
from typing import Protocol

from ...domain.session import Run, RunEvent, Session

RecordEvent = Callable[[RunEvent], Awaitable[None]]


class CodingAgent(Protocol):
    async def run(
        self,
        session: Session,
        run: Run,
        previous_run_ids: list[str],
        record: RecordEvent,
    ) -> str: ...

    async def delete_history(self, conversation_id: str) -> None: ...


class SessionWorkspaces(Protocol):
    async def delete(self, session: Session) -> None: ...

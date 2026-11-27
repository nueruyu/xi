from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ...domain.session import Instruction, Run, RunEvent, Session

RecordEvent = Callable[[RunEvent], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class FollowUpInbox:
    pending: Callable[[], Awaitable[list[Instruction]]]
    delivered: Callable[[str], Awaitable[None]]


class CodingAgent(ABC):
    @abstractmethod
    async def run(
        self,
        session: Session,
        run: Run,
        previous_run_ids: list[str],
        record: RecordEvent,
        follow_ups: FollowUpInbox | None = None,
    ) -> str: ...

    @abstractmethod
    async def delete_history(self, conversation_id: str) -> None: ...


class SessionWorkspaces(ABC):
    @abstractmethod
    async def delete(self, session: Session) -> None: ...

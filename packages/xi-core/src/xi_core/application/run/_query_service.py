from abc import ABC, abstractmethod

from ...domain.run import Instruction, RunId
from ...domain.session import SessionId
from ._view import RunView, SessionRunPage


class RunQueryService(ABC):
    @abstractmethod
    async def pending_instructions(self, run_id: RunId) -> list[Instruction] | None: ...

    @abstractmethod
    async def run(self, session_id: SessionId, run_id: RunId) -> RunView | None: ...

    @abstractmethod
    async def runs(
        self, session_id: SessionId, after: int | None = None
    ) -> SessionRunPage | None: ...

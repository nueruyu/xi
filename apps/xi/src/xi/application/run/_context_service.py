from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionId
from ._context import Context


class ContextService(ABC):
    @abstractmethod
    async def build(
        self, session_id: SessionId, run_id: RunId, *, instruction: str
    ) -> Context: ...

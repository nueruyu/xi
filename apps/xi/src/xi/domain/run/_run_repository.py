from abc import ABC, abstractmethod

from .._ids import RunId, SessionId
from ._run import Run


class RunRepository(ABC):
    @abstractmethod
    async def add(self, run: Run) -> None: ...
    @abstractmethod
    async def save(self, run: Run) -> None: ...
    @abstractmethod
    async def get(self, run_id: RunId) -> Run | None: ...
    @abstractmethod
    async def get_in_session(
        self, session_id: SessionId, run_id: RunId
    ) -> Run | None: ...
    @abstractmethod
    async def has_queued(self, session_id: SessionId) -> bool: ...
    @abstractmethod
    async def has_queued_before(self, run: Run) -> bool: ...
    @abstractmethod
    async def queued(self) -> list[Run]: ...
    @abstractmethod
    async def previous_finished_run_id(self, run: Run) -> RunId | None: ...
    @abstractmethod
    async def recent_finished_run_ids(
        self,
        session_id: SessionId,
        through_run_id: RunId,
        *,
        after_run_id: RunId | None,
        limit: int,
    ) -> list[RunId]: ...
    @abstractmethod
    async def executing(self) -> list[RunId]: ...

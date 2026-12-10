from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionId, SessionSummary, SessionSummaryCheckpoint


class SessionSummarizer(ABC):
    @abstractmethod
    async def suggest_title(
        self,
        session_id: SessionId,
        previous: SessionSummary | None,
        run_id: RunId,
        prompt: str,
    ) -> str: ...

    @abstractmethod
    async def summarize(
        self,
        session_id: SessionId,
        previous: SessionSummaryCheckpoint | None,
        run_id: RunId,
    ) -> str: ...

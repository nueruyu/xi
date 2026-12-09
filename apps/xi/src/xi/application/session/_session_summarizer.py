from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionSummary, SessionSummaryInput


class SessionSummarizer(ABC):
    @abstractmethod
    async def suggest_title(
        self, previous: SessionSummary | None, run_id: RunId, prompt: str
    ) -> str: ...

    @abstractmethod
    async def summarize(
        self, previous: SessionSummary | None, current: SessionSummaryInput
    ) -> str: ...

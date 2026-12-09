from abc import ABC, abstractmethod

from ...domain.session import SessionSummary, SessionSummaryInput


class SessionSummarizer(ABC):
    @abstractmethod
    async def summarize(
        self, previous: SessionSummary | None, current: SessionSummaryInput
    ) -> SessionSummary: ...

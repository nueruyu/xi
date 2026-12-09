from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.session import SessionSummary, SessionSummaryInput


class SessionSummarizer(ABC):
    @abstractmethod
    async def summarize_initial(self, run_id: RunId, prompt: str) -> SessionSummary: ...

    @abstractmethod
    async def summarize(
        self, previous: SessionSummary | None, current: SessionSummaryInput
    ) -> SessionSummary: ...

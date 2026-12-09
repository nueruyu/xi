from abc import ABC, abstractmethod

from ...domain.run import RunId, RunStatus, RunSummary
from ...domain.session import SessionId


class RunSummarizer(ABC):
    @abstractmethod
    async def summarize(
        self, session_id: SessionId, run_id: RunId, status: RunStatus
    ) -> RunSummary: ...

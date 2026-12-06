from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.run import RunId, RunStatus
from ...domain.session import SessionId


@dataclass(frozen=True, slots=True)
class RunSummaryResult:
    title: str
    content: str


class RunSummarizer(ABC):
    @abstractmethod
    async def summarize(
        self, session_id: SessionId, run_id: RunId, status: RunStatus
    ) -> RunSummaryResult: ...

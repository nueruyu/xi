from abc import ABC, abstractmethod
from collections.abc import AsyncIterable
from dataclasses import dataclass

from ...domain.run import RunId, RunStatus
from ..history import HistoryEntry


@dataclass(frozen=True, slots=True)
class RunSummaryResult:
    title: str
    content: str


class RunSummarizer(ABC):
    @abstractmethod
    async def summarize(
        self, run_id: RunId, status: RunStatus, records: AsyncIterable[HistoryEntry]
    ) -> RunSummaryResult: ...

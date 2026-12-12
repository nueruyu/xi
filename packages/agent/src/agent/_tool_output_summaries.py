import asyncio
import logging

from ._observer import AgentObserver
from .events import ToolOutputSummarized

_log = logging.getLogger(__name__)


class ToolOutputSummaries:
    """Accept at most one useful summary for each delivered execution."""

    def __init__(self, observer: AgentObserver) -> None:
        self._observer = observer
        self._delivered: set[str] = set()
        self._summarized: set[str] = set()
        self._lock = asyncio.Lock()

    def mark_delivered(self, execution_id: str) -> None:
        self._delivered.add(execution_id)

    def eligible(self, execution_id: str) -> bool:
        return (
            execution_id in self._delivered and execution_id not in self._summarized
        )

    async def record(self, summary: ToolOutputSummarized) -> bool:
        async with self._lock:
            if (
                not self.eligible(summary.execution_id)
                or not summary.content.strip()
                or not 0 < summary.summary_bytes < summary.original_bytes
            ):
                return False
            try:
                await self._observer.on_event(summary)
            except Exception:
                _log.exception("Could not record tool output summary")
                return False
            self._summarized.add(summary.execution_id)
            return True

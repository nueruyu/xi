import asyncio
import logging

from ._observer import AgentObserver
from .events import ToolExecutionSummarized

_log = logging.getLogger(__name__)


class ToolExecutionSummaries:
    """Accept at most one useful summary for each delivered execution."""

    def __init__(self, observer: AgentObserver, *, run_id: str) -> None:
        self._observer = observer
        self._run_id = run_id
        self._delivered: set[str] = set()
        self._summarized: set[str] = set()
        self._lock = asyncio.Lock()

    def mark_delivered(self, execution_id: str) -> None:
        self._delivered.add(execution_id)

    def eligible(self, execution_id: str) -> bool:
        return self.ineligibility_reason(execution_id) is None

    def ineligibility_reason(self, execution_id: str) -> str | None:
        if execution_id not in self._delivered:
            return "not_delivered"
        if execution_id in self._summarized:
            return "already_summarized"
        return None

    async def record(self, summary: ToolExecutionSummarized) -> bool:
        async with self._lock:
            reason = self.ineligibility_reason(summary.execution_id)
            if reason is None:
                if not summary.content.strip():
                    reason = "blank_summary"
                elif not 0 < summary.summary_bytes < summary.original_bytes:
                    reason = "non_reducing_summary"
            if reason is not None:
                _log.debug(
                    "tool_summary.rejected run_id=%s execution_id=%s reason=%s",
                    self._run_id,
                    summary.execution_id,
                    reason,
                )
                return False
            try:
                await self._observer.on_event(summary)
            except Exception:
                _log.exception(
                    "tool_summary.rejected run_id=%s execution_id=%s "
                    "reason=recording_failed",
                    self._run_id,
                    summary.execution_id,
                )
                return False
            self._summarized.add(summary.execution_id)
            _log.debug(
                "tool_summary.accepted run_id=%s execution_id=%s "
                "original_bytes=%d summary_bytes=%d",
                self._run_id,
                summary.execution_id,
                summary.original_bytes,
                summary.summary_bytes,
            )
            return True

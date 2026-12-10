from abc import ABC, abstractmethod

from ..domain.run import RunId


class HistoryRecorder(ABC):
    """Append an event inside the caller's transaction."""

    @abstractmethod
    async def record(
        self,
        run_id: RunId,
        kind: str,
        text: str,
        detail: str | None = None,
        *,
        repository: str | None = None,
    ) -> None: ...

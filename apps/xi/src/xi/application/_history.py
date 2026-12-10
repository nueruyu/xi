from abc import ABC, abstractmethod

from ..domain.run import OutputId, RunId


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
        output_id: OutputId | None = None,
        final_output_ids: tuple[OutputId, ...] | None = None,
    ) -> None: ...

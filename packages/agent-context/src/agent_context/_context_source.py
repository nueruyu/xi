from abc import ABC, abstractmethod
from collections.abc import Sequence

from ._context import ContextEntry


class ContextSource(ABC):
    @abstractmethod
    async def list_entries(self) -> Sequence[ContextEntry]: ...

    @abstractmethod
    async def load(
        self, reference: str, representation: str, *, max_tokens: int
    ) -> str | None:
        """Load a representation, or return None if it is unavailable or too large."""
        ...

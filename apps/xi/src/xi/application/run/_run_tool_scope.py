from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager

from ...domain.run import RunId


class RunToolScope(ABC):
    @abstractmethod
    def open(self, run_id: RunId) -> AbstractAsyncContextManager[None]:
        """Accept tool executions until the scope exits and all tools are stopped."""
        ...

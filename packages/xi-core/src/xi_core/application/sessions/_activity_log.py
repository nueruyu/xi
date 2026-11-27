from abc import ABC, abstractmethod

from ._activity import RunEvent


class RunActivityLog(ABC):
    @abstractmethod
    async def append(self, event: RunEvent) -> None: ...

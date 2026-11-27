from abc import ABC, abstractmethod

from ...domain.run import PublicationResult


class PublicationResults(ABC):
    @abstractmethod
    async def record(self, result: PublicationResult) -> None: ...

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.publication import PublicationProposal
from ...domain.run import RunId


@dataclass(frozen=True, slots=True)
class PublicationDiff:
    base_commit: str
    patch: str


class PublicationDiffReader(ABC):
    @abstractmethod
    async def read(
        self, run_id: RunId, proposal: PublicationProposal
    ) -> PublicationDiff: ...

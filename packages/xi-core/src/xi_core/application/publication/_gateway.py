from abc import ABC, abstractmethod
from dataclasses import dataclass

from ...domain.publication import (
    PublicationProposal,
    PublicationTarget,
    PullRequestProposal,
)
from ...domain.run import RunId


@dataclass(frozen=True, slots=True)
class PublicationCandidate:
    target: PublicationTarget
    commit: str
    base_branch: str
    already_pushed: bool = False


@dataclass(frozen=True, slots=True)
class PullRequestLink:
    url: str
    title: str


class PublicationGateway(ABC):
    @abstractmethod
    async def candidate(
        self, run_id: RunId, repository: str
    ) -> PublicationCandidate: ...

    @abstractmethod
    async def push(self, run_id: RunId, proposal: PublicationProposal) -> str: ...

    @abstractmethod
    async def open_pull_request(
        self, run_id: RunId, proposal: PullRequestProposal
    ) -> PullRequestLink: ...

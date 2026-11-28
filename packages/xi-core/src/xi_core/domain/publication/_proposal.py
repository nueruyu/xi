from dataclasses import dataclass
from typing import Literal

PublicationAction = Literal["read", "push", "pull_request"]


@dataclass(frozen=True, slots=True)
class PublicationTarget:
    repository: str
    branch: str


@dataclass(frozen=True, slots=True)
class PublicationScope:
    action: PublicationAction
    target: PublicationTarget


@dataclass(frozen=True, slots=True)
class PushProposal:
    target: PublicationTarget
    commit: str

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope("push", self.target)


@dataclass(frozen=True, slots=True)
class PullRequestProposal:
    target: PublicationTarget
    commit: str
    base_branch: str
    title: str
    body: str

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope("pull_request", self.target)


@dataclass(frozen=True, slots=True)
class ReadProposal:
    target: PublicationTarget
    commit: str = ""

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope("read", self.target)


PublicationProposal = ReadProposal | PushProposal | PullRequestProposal

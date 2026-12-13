from dataclasses import dataclass
from typing import Literal

from ..repository_access import RepositoryOperation

PublicationAction = (
    RepositoryOperation | Literal["manage_branch", "manage_pull_request"]
)
MetadataAction = Literal[
    "pull_request_update", "pull_request_merge", "issue_write", "comment_write"
]


@dataclass(frozen=True, slots=True)
class PublicationTarget:
    repository: str
    branch: str = ""
    number: int | None = None
    comment_id: str | None = None


@dataclass(frozen=True, slots=True)
class PublicationScope:
    action: PublicationAction
    target: PublicationTarget


@dataclass(frozen=True, slots=True)
class PushProposal:
    target: PublicationTarget
    commit: str
    creating: bool = False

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


@dataclass(frozen=True, slots=True)
class MetadataProposal:
    target: PublicationTarget
    action: MetadataAction
    operation: str
    changes: str
    commit: str = ""

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope(self.action, self.target)


@dataclass(frozen=True, slots=True)
class ManageTargetProposal:
    target: PublicationTarget
    commit: str = ""

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope(
            "manage_branch" if self.target.number is None else "manage_pull_request",
            self.target,
        )


PublicationProposal = (
    ReadProposal
    | PushProposal
    | PullRequestProposal
    | MetadataProposal
    | ManageTargetProposal
)

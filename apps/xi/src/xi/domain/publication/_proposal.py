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
class RepositoryTarget:
    repository: str


@dataclass(frozen=True, slots=True)
class BranchTarget:
    repository: str
    branch: str

    def __post_init__(self) -> None:
        if not self.branch:
            raise ValueError("A branch name is required.")


@dataclass(frozen=True, slots=True)
class PullRequestTarget:
    repository: str
    number: int

    def __post_init__(self) -> None:
        if self.number <= 0:
            raise ValueError("A positive pull request number is required.")


@dataclass(frozen=True, slots=True)
class IssueTarget:
    repository: str
    number: int

    def __post_init__(self) -> None:
        if self.number <= 0:
            raise ValueError("A positive issue number is required.")


@dataclass(frozen=True, slots=True)
class CommentTarget:
    repository: str
    number: int
    comment_id: str | None = None

    def __post_init__(self) -> None:
        if self.number <= 0:
            raise ValueError("A positive issue or pull request number is required.")
        if self.comment_id == "":
            raise ValueError("A comment ID cannot be empty.")


PublicationTarget = (
    RepositoryTarget | BranchTarget | PullRequestTarget | IssueTarget | CommentTarget
)


@dataclass(frozen=True, slots=True)
class PublicationScope:
    action: PublicationAction
    target: PublicationTarget


@dataclass(frozen=True, slots=True)
class PushProposal:
    target: BranchTarget
    commit: str
    creating: bool = False

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope("push", self.target)


@dataclass(frozen=True, slots=True)
class PullRequestProposal:
    target: BranchTarget
    commit: str
    base_branch: str
    title: str
    body: str

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope("pull_request", self.target)


@dataclass(frozen=True, slots=True)
class ReadProposal:
    target: RepositoryTarget
    commit: str = ""

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope("read", self.target)


@dataclass(frozen=True, slots=True)
class MergePreview:
    base_branch: str
    base_commit: str
    head_commit: str
    patch: str


@dataclass(frozen=True, slots=True)
class MetadataProposal:
    target: RepositoryTarget | PullRequestTarget | IssueTarget | CommentTarget
    action: MetadataAction
    operation: str
    changes: dict[str, object]
    merge_preview: MergePreview | None = None

    @property
    def commit(self) -> str:
        return self.merge_preview.head_commit if self.merge_preview else ""

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope(self.action, self.target)


@dataclass(frozen=True, slots=True)
class ManageTargetProposal:
    target: BranchTarget | PullRequestTarget
    commit: str = ""

    @property
    def scope(self) -> PublicationScope:
        return PublicationScope(
            "manage_branch"
            if isinstance(self.target, BranchTarget)
            else "manage_pull_request",
            self.target,
        )


PublicationProposal = (
    ReadProposal
    | PushProposal
    | PullRequestProposal
    | MetadataProposal
    | ManageTargetProposal
)

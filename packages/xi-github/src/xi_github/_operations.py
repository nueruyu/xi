from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class RepositoryRead:
    repository: str


@dataclass(frozen=True, slots=True)
class BranchPush:
    repository: str
    branch: str
    commit: str
    creating: bool = False


@dataclass(frozen=True, slots=True)
class PullRequestCreation:
    repository: str
    head: str
    commit: str
    base: str
    title: str
    body: str


MetadataAction = Literal[
    "pull_request_update", "pull_request_merge", "issue_write", "comment_write"
]


@dataclass(frozen=True, slots=True)
class MergeReview:
    base_branch: str
    base_commit: str
    head_commit: str
    patch: str


@dataclass(frozen=True, slots=True)
class MetadataWrite:
    repository: str
    action: MetadataAction
    operation: str
    changes: dict[str, object]
    number: int | None = None
    comment_id: str | None = None
    subject_is_pull_request: bool = False
    merge_review: MergeReview | None = None


@dataclass(frozen=True, slots=True)
class CreatedBranch:
    repository: str
    branch: str


@dataclass(frozen=True, slots=True)
class CreatedPullRequest:
    repository: str
    number: int


CreatedTarget = CreatedBranch | CreatedPullRequest
RepositoryOperation = RepositoryRead | BranchPush | PullRequestCreation | MetadataWrite

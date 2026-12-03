from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RepositoryRead:
    repository: str


@dataclass(frozen=True, slots=True)
class BranchPush:
    repository: str
    branch: str
    commit: str


@dataclass(frozen=True, slots=True)
class PullRequestCreation:
    repository: str
    head: str
    commit: str
    base: str
    title: str
    body: str


RepositoryOperation = RepositoryRead | BranchPush | PullRequestCreation

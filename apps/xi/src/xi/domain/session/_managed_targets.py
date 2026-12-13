from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ManagedBranch:
    repository: str
    branch: str

    def __post_init__(self) -> None:
        if not self.branch:
            raise ValueError("A branch name is required.")


@dataclass(frozen=True, slots=True)
class ManagedPullRequest:
    repository: str
    number: int

    def __post_init__(self) -> None:
        if self.number <= 0:
            raise ValueError("A positive pull request number is required.")


ManagedTarget = ManagedBranch | ManagedPullRequest

from dataclasses import dataclass
from typing import Literal

from .._ids import RunId

PublicationAction = Literal["push", "pull_request"]


@dataclass(frozen=True, slots=True)
class PublicationScope:
    action: PublicationAction
    repository: str
    branch: str


@dataclass(frozen=True, slots=True)
class PublicationProposal:
    scope: PublicationScope
    commit: str
    title: str | None = None
    body: str | None = None
    base_branch: str | None = None


@dataclass(frozen=True, slots=True)
class PublicationResult:
    run_id: RunId
    scope: PublicationScope
    commit: str
    pull_request_url: str | None = None
    title: str | None = None

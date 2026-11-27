from dataclasses import dataclass

from .._ids import RunId
from ._proposal import PublicationTarget


@dataclass(frozen=True, slots=True)
class PublishedCommit:
    run_id: RunId
    target: PublicationTarget
    commit: str


@dataclass(frozen=True, slots=True)
class PublishedPullRequest:
    run_id: RunId
    target: PublicationTarget
    commit: str
    url: str
    title: str


PublishedEffect = PublishedCommit | PublishedPullRequest

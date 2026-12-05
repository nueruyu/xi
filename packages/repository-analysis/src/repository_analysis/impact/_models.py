from dataclasses import dataclass
from typing import NotRequired, TypedDict

from ..project import Ecosystem, Project, ProjectId


class ImpactRule(TypedDict):
    paths: list[str]
    projects: NotRequired[list[ProjectId]]
    ecosystems: NotRequired[list[Ecosystem]]


class ImpactPolicy(TypedDict, total=False):
    ignore: list[str]
    full_on: list[str]
    rules: list[ImpactRule]


@dataclass(frozen=True)
class AffectedProject:
    project: Project
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ImpactResult:
    projects: tuple[AffectedProject, ...]
    full: bool
    reasons: tuple[str, ...] = ()

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import NotRequired, TypedDict

ProjectId = str
Language = str
Ecosystem = str


class ProjectDefinition(TypedDict):
    root: str
    language: NotRequired[Language]
    source: NotRequired[str]
    options: NotRequired[dict[str, object]]
    dependencies: NotRequired[list[ProjectId]]


@dataclass(frozen=True)
class Project:
    id: ProjectId
    root: PurePosixPath
    language: Language
    source: PurePosixPath
    ecosystems: frozenset[Ecosystem]
    manifests: tuple[PurePosixPath, ...]
    options: dict[str, object] = field(default_factory=lambda: dict[str, object]())


@dataclass(frozen=True, order=True)
class Dependency:
    source: ProjectId
    target: ProjectId
    evidence: str

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal, NotRequired, TypedDict

ProjectId = str
Language = Literal["python", "typescript"]
Ecosystem = Literal["python", "npm"]


class ProjectDefinition(TypedDict):
    root: str
    language: NotRequired[Language]
    source: NotRequired[str]
    module: NotRequired[str]
    tsconfig: NotRequired[str]
    dependencies: NotRequired[list[ProjectId]]


@dataclass(frozen=True)
class Project:
    id: ProjectId
    root: PurePosixPath
    language: Language
    source: PurePosixPath
    ecosystems: frozenset[Ecosystem]
    manifests: tuple[PurePosixPath, ...]
    module: str | None = None
    tsconfig: str | None = None


@dataclass(frozen=True, order=True)
class Dependency:
    source: ProjectId
    target: ProjectId
    evidence: str

import tomllib
from pathlib import Path
from typing import TypedDict, cast

from .architecture import ArchitecturePolicy
from .impact import ImpactPolicy
from .project import ProjectDefinition, ProjectId


class RepositoryPolicy(TypedDict, total=False):
    projects: dict[ProjectId, ProjectDefinition]
    impact: ImpactPolicy
    architecture: ArchitecturePolicy


def load_policy(path: Path | None) -> RepositoryPolicy:
    if path is None:
        return {}
    return cast(RepositoryPolicy, tomllib.loads(path.read_text(encoding="utf-8")))

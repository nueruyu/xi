from dataclasses import dataclass
from pathlib import PurePosixPath

from ._models import Ecosystem


@dataclass(frozen=True)
class ManifestDependency:
    name: str
    path: str | None = None
    local: bool = False


@dataclass(frozen=True)
class Manifest:
    path: PurePosixPath
    ecosystem: Ecosystem
    name: str
    dependencies: tuple[ManifestDependency, ...]
    diagnostics: tuple[str, ...] = ()

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..project import Language, Project
from ._policy import DependencyRule, ResolvedProject, Scope
from ._result import CheckResult


@dataclass(frozen=True)
class ArchitectureAdapter:
    """Language-specific interpretation and implementation of architecture rules."""

    language: Language
    suffixes: frozenset[str]
    dependency_scopes: frozenset[Scope]
    source_root: Callable[[Project], PurePosixPath]
    check: Callable[
        [Path, Mapping[str, ResolvedProject], Sequence[DependencyRule]], CheckResult
    ]
    ignored_entries: frozenset[str] = frozenset()
    supports_library_allowlist: bool = False

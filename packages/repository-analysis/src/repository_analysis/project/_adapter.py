from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ._manifest import Manifest
from ._models import Ecosystem, Language, ProjectId


@dataclass(frozen=True)
class DiscoveryAdapter:
    """Manifest and workspace conventions supplied by an ecosystem adapter."""

    ecosystem: Ecosystem
    language: Language
    manifest_name: str
    workspace_roots: Callable[[Path], set[PurePosixPath]]
    read_manifest: Callable[[Path, PurePosixPath], Manifest | None]
    resolve_options: Callable[
        [Path, ProjectId, Manifest | None, dict[str, object]], dict[str, object]
    ]
    additional_definition_filenames: frozenset[str] = frozenset()

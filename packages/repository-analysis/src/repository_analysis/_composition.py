from pathlib import Path

from .adapters import javascript, python
from .architecture import ArchitecturePolicy, CheckResult
from .architecture import check_architecture as _check_architecture
from .project import (
    Language,
    ProjectCatalog,
    ProjectDefinition,
    ProjectGraph,
    ProjectId,
)
from .project import discover_projects as _discover_projects

DISCOVERY_ADAPTERS = (python.discovery, javascript.discovery)
ARCHITECTURE_ADAPTERS = {
    adapter.language: adapter
    for adapter in (python.architecture, javascript.architecture)
}


def discover_projects(
    root: Path, definitions: dict[ProjectId, ProjectDefinition] | None = None
) -> ProjectGraph:
    return _discover_projects(root, definitions, adapters=DISCOVERY_ADAPTERS)


def check_architecture(
    root: Path,
    catalog: ProjectCatalog,
    policy: ArchitecturePolicy,
    *,
    language: Language | None = None,
) -> CheckResult:
    return _check_architecture(
        root, catalog, policy, adapters=ARCHITECTURE_ADAPTERS, language=language
    )

from dataclasses import dataclass
from pathlib import PurePosixPath

from ._models import Dependency, Project, ProjectId


@dataclass(frozen=True)
class ProjectCatalog:
    projects: tuple[Project, ...]

    def __post_init__(self) -> None:
        if len({project.id for project in self.projects}) != len(self.projects):
            raise ValueError("Duplicate project ID")
        if len({project.root for project in self.projects}) != len(self.projects):
            raise ValueError("Duplicate project root")

    def get(self, project_id: ProjectId) -> Project:
        for project in self.projects:
            if project.id == project_id:
                return project
        raise KeyError(project_id)

    def owner_of(self, path: PurePosixPath) -> Project | None:
        return max(
            (project for project in self.projects if path.is_relative_to(project.root)),
            key=lambda project: len(project.root.parts),
            default=None,
        )


@dataclass(frozen=True)
class ProjectGraph:
    catalog: ProjectCatalog
    dependencies: tuple[Dependency, ...]
    diagnostics: tuple[str, ...] = ()
    definition_filenames: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        for dependency in self.dependencies:
            self.catalog.get(dependency.source)
            self.catalog.get(dependency.target)

    def dependencies_of(
        self, project_id: ProjectId, *, transitive: bool = False
    ) -> frozenset[ProjectId]:
        return self._walk(project_id, False, transitive)

    def dependents_of(
        self, project_id: ProjectId, *, transitive: bool = False
    ) -> frozenset[ProjectId]:
        return self._walk(project_id, True, transitive)

    def _walk(
        self, project_id: ProjectId, reverse: bool, transitive: bool
    ) -> frozenset[ProjectId]:
        self.catalog.get(project_id)
        visited = {project_id}
        pending = [project_id]
        while pending:
            current = pending.pop()
            for edge in self.dependencies:
                source, target = (
                    (edge.target, edge.source)
                    if reverse
                    else (edge.source, edge.target)
                )
                if source == current and target not in visited:
                    visited.add(target)
                    if transitive:
                        pending.append(target)
        return frozenset(visited - {project_id})

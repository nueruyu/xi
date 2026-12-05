from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import cast

from ._adapter import DiscoveryAdapter
from ._graph import ProjectCatalog, ProjectGraph
from ._manifest import Manifest
from ._models import Dependency, Ecosystem, Project, ProjectDefinition, ProjectId


def relative_path(path: str) -> PurePosixPath:
    relative = PurePosixPath(path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Expected a repository-relative path: {path}")
    return relative


def workspace_members(root: Path, patterns: list[str]) -> set[PurePosixPath]:
    return {
        PurePosixPath(path.relative_to(root).as_posix())
        for pattern in patterns
        for path in root.glob(str(relative_path(pattern)))
        if path.is_dir()
    }


def discover_projects(
    root: Path,
    definitions: dict[ProjectId, ProjectDefinition] | None = None,
    *,
    adapters: Sequence[DiscoveryAdapter],
) -> ProjectGraph:
    root = root.resolve()
    configured = {
        relative_path(definition["root"]): (project_id, definition)
        for project_id, definition in (definitions or {}).items()
    }
    if len(configured) != len(definitions or {}):
        raise ValueError("Duplicate configured project root")
    by_language = {adapter.language: adapter for adapter in adapters}
    by_ecosystem = {adapter.ecosystem: adapter for adapter in adapters}
    if len(by_ecosystem) != len(adapters):
        raise ValueError("Duplicate discovery ecosystem")
    roots = set(configured)
    for adapter in adapters:
        roots.update(adapter.workspace_roots(root))

    projects: list[Project] = []
    dependencies: set[Dependency] = set()
    diagnostics: list[str] = []
    manifests_by_id: dict[ProjectId, list[Manifest]] = {}
    aliases: dict[tuple[Ecosystem, str], ProjectId] = {}
    for directory in sorted(roots):
        if not (root / directory).resolve().is_relative_to(root):
            diagnostics.append(f"{directory}: project root escapes the repository")
            continue
        manifests = [
            manifest
            for adapter in adapters
            if (root / directory / adapter.manifest_name).is_file()
            and (root / directory / adapter.manifest_name)
            .resolve()
            .is_relative_to(root)
            if (
                manifest := adapter.read_manifest(
                    root, directory / adapter.manifest_name
                )
            )
            is not None
        ]
        entry = configured.get(directory)
        if not manifests and entry is None:
            diagnostics.append(f"{directory}: no supported project manifest")
            continue
        if not (root / directory).is_dir():
            diagnostics.append(f"{directory}: missing project directory")
        inferred = manifests[0] if manifests else None
        project_id, definition = (
            entry
            if entry
            else (
                inferred.name if inferred else str(directory),
                cast(ProjectDefinition, {"root": str(directory)}),
            )
        )
        language = definition.get("language")
        if language is None:
            if inferred is None:
                raise ValueError(f"{directory}: specify a project language")
            language = by_ecosystem[inferred.ecosystem].language
        if language not in by_language:
            raise ValueError(f"Unsupported language: {language}")
        adapter = by_language[language]
        ecosystems = frozenset(manifest.ecosystem for manifest in manifests)
        if not ecosystems:
            ecosystems = frozenset((adapter.ecosystem,))
        source = relative_path(
            definition.get(
                "source", "src" if (root / directory / "src").is_dir() else "."
            )
        )
        primary = next(
            (
                manifest
                for manifest in manifests
                if manifest.ecosystem == adapter.ecosystem
            ),
            None,
        )
        options = adapter.resolve_options(
            root / directory, project_id, primary, definition.get("options", {})
        )
        project = Project(
            project_id,
            directory,
            language,
            source,
            ecosystems,
            tuple(manifest.path for manifest in manifests),
            options,
        )
        projects.append(project)
        manifests_by_id[project_id] = manifests
        for manifest in manifests:
            key = (manifest.ecosystem, manifest.name)
            if key in aliases and aliases[key] != project_id:
                raise ValueError(f"Duplicate manifest name: {key}")
            aliases[key] = project_id
            diagnostics.extend(manifest.diagnostics)

    catalog = ProjectCatalog(tuple(sorted(projects, key=lambda project: project.id)))
    by_root = {project.root: project.id for project in catalog.projects}
    for project in catalog.projects:
        for manifest in manifests_by_id[project.id]:
            for reference in manifest.dependencies:
                target = aliases.get((manifest.ecosystem, reference.name))
                if reference.path is not None:
                    resolved = (root / project.root / reference.path).resolve()
                    target = (
                        by_root.get(
                            PurePosixPath(resolved.relative_to(root).as_posix())
                        )
                        if resolved.is_relative_to(root)
                        else None
                    )
                if target is not None and target != project.id:
                    dependencies.add(Dependency(project.id, target, str(manifest.path)))
                elif target is None and reference.local:
                    diagnostics.append(
                        f"{manifest.path}: unresolved local dependency {reference.name}"
                    )
        entry = configured.get(project.root)
        if entry:
            for target in entry[1].get("dependencies", []):
                catalog.get(target)
                if target != project.id:
                    dependencies.add(
                        Dependency(project.id, target, "configured dependency")
                    )
    filenames = frozenset(
        name
        for adapter in adapters
        for name in (adapter.manifest_name, *adapter.additional_definition_filenames)
    )
    return ProjectGraph(
        catalog, tuple(sorted(dependencies)), tuple(sorted(set(diagnostics))), filenames
    )

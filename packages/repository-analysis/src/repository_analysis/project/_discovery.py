import json
import tomllib
from pathlib import Path, PurePosixPath
from typing import cast

from ._graph import ProjectCatalog, ProjectGraph
from ._manifest import Manifest
from ._models import (
    Dependency,
    Ecosystem,
    Language,
    Project,
    ProjectDefinition,
    ProjectId,
)
from ._npm import read_npm
from ._python import read_python

_MANIFESTS = {"pyproject.toml": read_python, "package.json": read_npm}


def _relative(path: str) -> PurePosixPath:
    relative = PurePosixPath(path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Expected a repository-relative path: {path}")
    return relative


def _members(root: Path, patterns: list[str]) -> set[PurePosixPath]:
    return {
        PurePosixPath(path.relative_to(root).as_posix())
        for pattern in patterns
        for path in root.glob(str(_relative(pattern)))
        if path.is_dir()
    }


def _workspace_roots(root: Path) -> set[PurePosixPath]:
    roots: set[PurePosixPath] = set()
    if (root / "pyproject.toml").is_file():
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        workspace = data.get("tool", {}).get("uv", {}).get("workspace", {})
        roots.update(
            _members(root, workspace.get("members", []))
            - _members(root, workspace.get("exclude", []))
        )
        if data.get("project", {}).get("name"):
            roots.add(PurePosixPath("."))
    if (root / "package.json").is_file():
        data = json.loads((root / "package.json").read_text(encoding="utf-8"))
        workspace = data.get("workspaces")
        if isinstance(workspace, dict):
            workspace = cast(dict[str, object], workspace).get("packages", [])
        if isinstance(workspace, list):
            patterns = cast(list[str], workspace)
            positive = [item for item in patterns if not item.startswith("!")]
            negative = [item[1:] for item in patterns if item.startswith("!")]
            roots.update(_members(root, positive) - _members(root, negative))
        elif data.get("name"):
            roots.add(PurePosixPath("."))
    return roots


def discover_projects(
    root: Path, definitions: dict[ProjectId, ProjectDefinition] | None = None
) -> ProjectGraph:
    root = root.resolve()
    configured = {
        _relative(definition["root"]): (project_id, definition)
        for project_id, definition in (definitions or {}).items()
    }
    if len(configured) != len(definitions or {}):
        raise ValueError("Duplicate configured project root")
    projects: list[Project] = []
    dependencies: set[Dependency] = set()
    diagnostics: list[str] = []
    manifests_by_id: dict[ProjectId, list[Manifest]] = {}
    aliases: dict[tuple[Ecosystem, str], ProjectId] = {}
    for directory in sorted(_workspace_roots(root) | configured.keys()):
        if not (root / directory).resolve().is_relative_to(root):
            diagnostics.append(f"{directory}: project root escapes the repository")
            continue
        manifests = [
            manifest
            for name, read in _MANIFESTS.items()
            if (root / directory / name).is_file()
            and (root / directory / name).resolve().is_relative_to(root)
            if (manifest := read(root, directory / name)) is not None
        ]
        entry = configured.get(directory)
        if not manifests and entry is None:
            diagnostics.append(f"{directory}: no supported project manifest")
            continue
        if not (root / directory).is_dir():
            diagnostics.append(f"{directory}: missing project directory")
        inferred = manifests[0] if manifests else None
        project_id, options = (
            entry
            if entry
            else (
                inferred.name if inferred else str(directory),
                cast(ProjectDefinition, {"root": str(directory)}),
            )
        )
        ecosystems: frozenset[Ecosystem] = frozenset(
            manifest.ecosystem for manifest in manifests
        )
        language: Language = options.get(
            "language", "python" if "python" in ecosystems else "typescript"
        )
        if language not in ("python", "typescript"):
            raise ValueError(f"Unsupported language: {language}")
        if not ecosystems:
            ecosystems = frozenset(("python" if language == "python" else "npm",))
        source = _relative(
            options.get("source", "src" if (root / directory / "src").is_dir() else ".")
        )
        module = options.get("module")
        if module is None and language == "python":
            module = (inferred.name if inferred else project_id).replace("-", "_")
        tsconfig = options.get("tsconfig")
        if tsconfig is None and (root / directory / "tsconfig.json").is_file():
            tsconfig = "tsconfig.json"
        project = Project(
            project_id,
            directory,
            language,
            source,
            ecosystems,
            tuple(manifest.path for manifest in manifests),
            module,
            tsconfig,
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
    return ProjectGraph(
        catalog, tuple(sorted(dependencies)), tuple(sorted(set(diagnostics)))
    )

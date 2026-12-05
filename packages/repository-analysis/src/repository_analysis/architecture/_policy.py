from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict

from ..project import Language, Project, ProjectCatalog
from ._layout import layer_children

if TYPE_CHECKING:
    from ._adapter import ArchitectureAdapter

Scope = Literal["direct", "transitive"]


class FeatureDependencies(TypedDict, total=False):
    shared: list[str]
    allow: dict[str, list[str]]


class Layer(TypedDict):
    path: str
    feature_entry: NotRequired[str]
    allowed_entries: NotRequired[list[str]]
    feature_dependencies: NotRequired[FeatureDependencies]


class Layout(TypedDict):
    layers: NotRequired[dict[str, Layer]]
    additional_entry_points: NotRequired[list[str]]


class Selector(TypedDict, total=False):
    project: str
    layer: str
    path: str


ForbiddenImport = TypedDict(
    "ForbiddenImport",
    {
        "name": NotRequired[str],
        "from": list[Selector],
        "to": list[Selector],
        "scope": Scope,
    },
)


class Dependencies(TypedDict, total=False):
    layer_order: list[str]
    forbidden: list[ForbiddenImport]


class NamingRule(TypedDict):
    id: str
    files: list[str]
    kinds: list[str]
    name_pattern: str


class PlacementRule(TypedDict):
    id: str
    files: list[str]
    allowed_paths: list[str]


class ProjectPolicy(Layout):
    dependencies: NotRequired[Dependencies]
    naming: NotRequired[list[NamingRule]]
    placement: NotRequired[list[PlacementRule]]
    options: NotRequired[dict[str, object]]


@dataclass(frozen=True)
class ResolvedProject:
    project: Project
    policy: ProjectPolicy


class Workspace(TypedDict, total=False):
    dependencies: Dependencies


@dataclass(frozen=True)
class Policy:
    projects: dict[str, ResolvedProject]
    workspace: Workspace


@dataclass(frozen=True)
class Endpoint:
    project: str
    path: str


@dataclass(frozen=True)
class DependencyRule:
    language: Language
    name: str
    scope: Scope
    sources: tuple[Endpoint, ...]
    targets: tuple[Endpoint, ...]


class ArchitecturePolicy(TypedDict, total=False):
    projects: dict[str, ProjectPolicy]
    workspace: Workspace


def resolve_policy(catalog: ProjectCatalog, policy: ArchitecturePolicy) -> Policy:
    configured = policy.get("projects", {})
    for project_id in configured:
        catalog.get(project_id)
    return Policy(
        {
            project.id: ResolvedProject(project, configured.get(project.id, {}))
            for project in catalog.projects
        },
        policy.get("workspace", {}),
    )


def _endpoint(
    projects: Mapping[str, ResolvedProject],
    adapters: Mapping[Language, ArchitectureAdapter],
    selector: Selector,
    owner: str | None,
) -> Endpoint:
    project_id = selector.get("project", owner)
    if project_id is None or project_id not in projects:
        raise ValueError(
            f"Unknown or missing project in dependency selector: {selector}"
        )
    if owner is not None and project_id != owner:
        raise ValueError(
            "Put dependencies between projects under workspace.dependencies"
        )
    resolved = projects[project_id]
    project = resolved.project
    if "layer" in selector and "path" in selector:
        raise ValueError(f"Choose either a layer or a path: {selector}")
    relative = selector.get("path")
    if "layer" in selector:
        layers = resolved.policy.get("layers", {})
        if selector["layer"] not in layers:
            raise ValueError(
                f"Unknown layer {selector['layer']} in project {project_id}"
            )
        relative = layers[selector["layer"]]["path"]
    path = (
        PurePosixPath(relative)
        if relative is not None
        else adapters[project.language].source_root(project)
    )
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Expected a project-relative dependency path: {path}")
    return Endpoint(project_id, str(project.root / path))


def resolve_dependencies(
    policy: Policy, adapters: Mapping[Language, ArchitectureAdapter]
) -> list[DependencyRule]:
    projects = policy.projects
    groups = [
        (key, resolved.policy.get("dependencies", {}))
        for key, resolved in projects.items()
    ]
    rules: list[DependencyRule] = []
    for owner, options in [*groups, (None, policy.workspace.get("dependencies", {}))]:
        for rule in options.get("forbidden", []):
            sources = tuple(
                _endpoint(projects, adapters, selector, owner)
                for selector in rule["from"]
            )
            targets = tuple(
                _endpoint(projects, adapters, selector, owner)
                for selector in rule["to"]
            )
            if not sources or not targets:
                raise ValueError(
                    "A dependency rule needs at least one source and target"
                )
            if (
                owner is None
                and len({point.project for point in (*sources, *targets)}) < 2
            ):
                raise ValueError(
                    "Workspace dependency rules must refer to multiple projects"
                )
            languages = {
                projects[point.project].project.language
                for point in (*sources, *targets)
            }
            if len(languages) != 1:
                raise ValueError("Dependency rules between languages are not supported")
            language = languages.pop()
            scope = rule["scope"]
            if scope not in adapters[language].dependency_scopes:
                raise ValueError(
                    f"{language} dependency rules do not support {scope!r} scope"
                )
            rules.append(
                DependencyRule(
                    language,
                    rule.get("name", "Forbidden dependency"),
                    scope,
                    sources,
                    targets,
                )
            )
    return rules


def resolve_feature_dependencies(
    root: Path, policy: Policy, adapters: Mapping[Language, ArchitectureAdapter]
) -> list[DependencyRule]:
    """Expand each opted-in layer into direct forbidden sibling imports."""
    rules: list[DependencyRule] = []
    for project_id, resolved in policy.projects.items():
        project = resolved.project
        for layer_id, layer in resolved.policy.get("layers", {}).items():
            options = layer.get("feature_dependencies")
            if options is None:
                continue
            entry = layer.get("feature_entry")
            label = f"{project_id}.{layer_id}"
            if not entry:
                raise ValueError(
                    f"{label}: feature_dependencies requires feature_entry"
                )
            adapter = adapters[project.language]
            if "direct" not in adapter.dependency_scopes:
                raise ValueError(f"{label}: direct dependency checks are not supported")
            path = project.root / layer["path"]
            directory = root / path
            if not directory.is_dir():
                continue  # Report the missing layer through the layout check.
            features = {
                child.name
                for child in layer_children(directory, adapter.ignored_entries)
                if child.is_dir() and (child / entry).is_file()
            }
            shared = set(options.get("shared", []))
            allow = options.get("allow", {})
            configured = (
                shared
                | set(allow)
                | {target for targets in allow.values() for target in targets}
            )
            if unknown := configured - features:
                raise ValueError(
                    f"{label}: unknown feature dependencies: {', '.join(sorted(unknown))}"
                )
            for feature in sorted(features):
                forbidden = features - {feature} - shared - set(allow.get(feature, []))
                if forbidden:
                    rules.append(
                        DependencyRule(
                            project.language,
                            f"{label}.{feature} must not import other features",
                            "direct",
                            (Endpoint(project_id, str(path / feature)),),
                            tuple(
                                Endpoint(project_id, str(path / target))
                                for target in sorted(forbidden)
                            ),
                        )
                    )
    return rules

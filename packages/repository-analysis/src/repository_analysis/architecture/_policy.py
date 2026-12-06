from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict

from ..project import Language, Project, ProjectCatalog

if TYPE_CHECKING:
    from ._adapter import ArchitectureAdapter

Scope = Literal["direct", "transitive"]


class Layer(TypedDict):
    path: str
    feature_entry: NotRequired[str]
    allowed_entries: NotRequired[list[str]]


class Layout(TypedDict):
    layers: NotRequired[dict[str, Layer]]
    additional_entry_points: NotRequired[list[str]]


class Selector(TypedDict, total=False):
    project: str
    layer: str
    path: str


DependencyException = TypedDict(
    "DependencyException",
    {"from": str | Selector, "to": str | Selector},
)


ForbiddenImport = TypedDict(
    "ForbiddenImport",
    {
        "name": NotRequired[str],
        "from": list[Selector],
        "to": list[Selector],
        "scope": Scope,
        "exclude_same": NotRequired[bool],
        "except": NotRequired[list[DependencyException]],
    },
)


class ModuleSelector(TypedDict):
    module: str


AllowedImport = TypedDict(
    "AllowedImport",
    {
        "name": NotRequired[str],
        "from": list[Selector],
        "to": list[ModuleSelector],
        "target": Literal["external"],
        "scope": Literal["direct"],
    },
)


class Dependencies(TypedDict, total=False):
    layer_order: list[str]
    forbidden: list[ForbiddenImport]
    allowed: list[AllowedImport]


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
    allowed_modules: tuple[str, ...] | None = None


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
    if set(selector) - {"project", "layer", "path"}:
        raise ValueError(f"Invalid source or internal dependency selector: {selector}")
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
    pattern = str(project.root / path)
    if relative is not None and relative.endswith("/"):
        pattern += "/"
    return Endpoint(project_id, pattern)


def _expand_endpoints(
    root: Path,
    endpoints: tuple[Endpoint, ...],
    projects: Mapping[str, ResolvedProject],
    adapters: Mapping[Language, ArchitectureAdapter],
) -> tuple[Endpoint, ...]:
    matches: dict[Endpoint, None] = {}
    for point in endpoints:
        project = projects[point.project].project
        relative = PurePosixPath(point.path).relative_to(project.root)
        if not any(symbol in relative.as_posix() for symbol in "*?["):
            matches[Endpoint(point.project, point.path.rstrip("/"))] = None
            continue
        adapter = adapters[project.language]
        project_root = root / project.root
        for path in sorted(project_root.glob(relative.as_posix())):
            if adapter.ignored_entries.intersection(
                path.relative_to(project_root).parts
            ):
                continue
            if not path.is_dir() and (
                point.path.endswith("/")
                or not path.is_file()
                or path.suffix not in adapter.suffixes
            ):
                continue
            matches[Endpoint(point.project, path.relative_to(root).as_posix())] = None
    return tuple(matches)


def _exception_selector(value: str | Selector) -> Selector:
    return {"path": value} if isinstance(value, str) else value


def _expand_rule(
    root: Path,
    projects: Mapping[str, ResolvedProject],
    adapters: Mapping[Language, ArchitectureAdapter],
    owner: str | None,
    rule: ForbiddenImport,
    sources: tuple[Endpoint, ...],
    targets: tuple[Endpoint, ...],
    language: Language,
) -> list[DependencyRule]:
    sources = _expand_endpoints(root, sources, projects, adapters)
    targets = _expand_endpoints(root, targets, projects, adapters)
    name = rule.get("name", "Forbidden dependency")
    scope = rule["scope"]
    excluded: set[tuple[Endpoint, Endpoint]] = set()
    for exception in rule.get("except", []):
        exception_sources, exception_targets = (
            _expand_endpoints(
                root,
                (_endpoint(projects, adapters, _exception_selector(selector), owner),),
                projects,
                adapters,
            )
            for selector in (exception["from"], exception["to"])
        )
        if not set(exception_sources) <= set(sources) or not set(
            exception_targets
        ) <= set(targets):
            raise ValueError(f"{name}: exception must select endpoints in the rule")
        excluded.update(
            (source, target)
            for source in exception_sources
            for target in exception_targets
        )
    if not sources or not targets:
        return []
    if not rule.get("exclude_same", False) and not excluded:
        return [DependencyRule(language, name, scope, sources, targets)]
    results: list[DependencyRule] = []
    for source in sources:
        forbidden = tuple(
            target
            for target in targets
            if not (rule.get("exclude_same", False) and source == target)
            and (source, target) not in excluded
        )
        if forbidden:
            results.append(DependencyRule(language, name, scope, (source,), forbidden))
    return results


def _resolve_allowed(
    root: Path,
    projects: Mapping[str, ResolvedProject],
    adapters: Mapping[Language, ArchitectureAdapter],
    owner: str | None,
    rule: AllowedImport,
) -> list[DependencyRule]:
    if rule["target"] != "external" or rule["scope"] != "direct":
        raise ValueError("Allowed dependencies require target='external' and scope='direct'")
    sources = tuple(
        _endpoint(projects, adapters, selector, owner) for selector in rule["from"]
    )
    if not sources:
        raise ValueError("An allowed dependency rule needs at least one source")
    modules: list[str] = []
    for selector in rule["to"]:
        if set(selector) != {"module"} or not selector["module"]:
            raise ValueError(f"Expected a module selector: {selector}")
        modules.append(selector["module"])
    languages = {projects[point.project].project.language for point in sources}
    if len(languages) != 1:
        raise ValueError("Allowed dependency rules must select one language")
    language = languages.pop()
    if not adapters[language].supports_external_modules:
        raise ValueError(f"{language} does not support external module rules")
    expanded = _expand_endpoints(root, sources, projects, adapters)
    if not expanded:
        return []
    return [
        DependencyRule(
            language,
            rule.get("name", "Allowed external dependencies"),
            "direct",
            expanded,
            (),
            tuple(modules),
        )
    ]


def resolve_dependencies(
    root: Path, policy: Policy, adapters: Mapping[Language, ArchitectureAdapter]
) -> list[DependencyRule]:
    projects = policy.projects
    groups = [
        (key, resolved.policy.get("dependencies", {}))
        for key, resolved in projects.items()
    ]
    rules: list[DependencyRule] = []
    for owner, options in [*groups, (None, policy.workspace.get("dependencies", {}))]:
        for allowed in options.get("allowed", []):
            rules.extend(_resolve_allowed(root, projects, adapters, owner, allowed))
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
            rules.extend(
                _expand_rule(
                    root, projects, adapters, owner, rule, sources, targets, language
                )
            )
    return rules

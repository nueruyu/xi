from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal, NotRequired, TypedDict, cast

from ..project import Language, ProjectCatalog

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


class RestrictedImports(TypedDict):
    packages: list[str]
    allowed_from: list[str]
    message: str


class JsxRestriction(TypedDict):
    files: list[str]
    attributes: list[str]
    elements: list[str]
    message: str


class ProjectPolicy(Layout):
    filename_pattern: NotRequired[str]
    dependencies: NotRequired[Dependencies]
    naming: NotRequired[list[NamingRule]]
    placement: NotRequired[list[PlacementRule]]
    restricted_imports: NotRequired[RestrictedImports]
    jsx_restrictions: NotRequired[list[JsxRestriction]]


class ResolvedProject(ProjectPolicy):
    root: str
    language: Language
    source: str
    module: NotRequired[str]
    tsconfig: NotRequired[str]


class Workspace(TypedDict, total=False):
    dependencies: Dependencies


class Policy(TypedDict):
    projects: dict[str, ResolvedProject]
    workspace: NotRequired[Workspace]


@dataclass(frozen=True)
class Endpoint:
    project: str
    path: str
    module: str | None = None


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
    projects: dict[str, ResolvedProject] = {}
    for project in catalog.projects:
        options = configured.get(project.id, {})
        resolved = cast(
            ResolvedProject,
            {
                **options,
                "root": project.root.as_posix(),
                "language": project.language,
                "source": project.source.as_posix(),
            },
        )
        if project.module is not None:
            resolved["module"] = project.module
        if project.tsconfig is not None:
            resolved["tsconfig"] = project.tsconfig
        projects[project.id] = resolved
    return {"projects": projects, "workspace": policy.get("workspace", {})}


def projects_for(policy: Policy, language: Language) -> list[ResolvedProject]:
    return [
        project
        for project in policy["projects"].values()
        if project["language"] == language
    ]


def python_root_module(project: ResolvedProject) -> str:
    if module := project.get("module"):
        return module
    raise ValueError(f"Expected a Python module for {project['root']}")


def python_module(project: ResolvedProject, path: PurePosixPath) -> str:
    root_module = python_root_module(project)
    source = PurePosixPath(project["source"], *root_module.split("."))
    if not path.is_relative_to(source):
        raise ValueError(f"{path} is outside the Python package {source}")
    parts = path.relative_to(source).parts
    if parts and path.suffix == ".py":
        parts = parts[:-1] if path.stem == "__init__" else (*parts[:-1], path.stem)
    return ".".join((root_module, *parts))


def _endpoint(
    projects: dict[str, ResolvedProject], selector: Selector, owner: str | None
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
    project = projects[project_id]
    if "layer" in selector and "path" in selector:
        raise ValueError(f"Choose either a layer or a path: {selector}")
    relative = selector.get("path")
    if "layer" in selector:
        layers = project.get("layers", {})
        if selector["layer"] not in layers:
            raise ValueError(
                f"Unknown layer {selector['layer']} in project {project_id}"
            )
        relative = layers[selector["layer"]]["path"]
    if relative is None:
        relative = project["source"]
        if project["language"] == "python":
            relative = str(
                PurePosixPath(relative, *python_root_module(project).split("."))
            )
    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Expected a project-relative dependency path: {relative}")
    return Endpoint(
        project_id,
        str(PurePosixPath(project["root"], path)),
        python_module(project, path) if project["language"] == "python" else None,
    )


def resolve_dependencies(policy: Policy) -> list[DependencyRule]:
    projects = policy["projects"]
    groups = [
        (key, project.get("dependencies", {})) for key, project in projects.items()
    ]
    rules: list[DependencyRule] = []
    for owner, options in [
        *groups,
        (None, policy.get("workspace", {}).get("dependencies", {})),
    ]:
        for rule in options.get("forbidden", []):
            sources = tuple(
                _endpoint(projects, selector, owner) for selector in rule["from"]
            )
            targets = tuple(
                _endpoint(projects, selector, owner) for selector in rule["to"]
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
            languages: set[Language] = {
                projects[point.project]["language"] for point in (*sources, *targets)
            }
            if len(languages) != 1:
                raise ValueError("Dependency rules between languages are not supported")
            language = languages.pop()
            scope = rule["scope"]
            if scope not in ("direct", "transitive"):
                raise ValueError(f"Invalid dependency scope: {scope}")
            if language == "typescript" and scope != "direct":
                raise ValueError(
                    "TypeScript dependency rules only support direct imports"
                )
            name = rule.get("name", "Forbidden dependency")
            rules.append(DependencyRule(language, name, scope, sources, targets))
    return rules

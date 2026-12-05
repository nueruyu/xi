from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import Iterable

from ..project import ProjectGraph, ProjectId
from ._models import AffectedProject, ImpactPolicy, ImpactResult

_MANIFEST_NAMES = {
    "pyproject.toml",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "pnpm-workspace.yaml",
}


def analyze_impact(
    graph: ProjectGraph,
    changes: Iterable[PurePosixPath],
    policy: ImpactPolicy | None = None,
    *,
    full: bool = False,
) -> ImpactResult:
    policy = policy or {}
    reasons: dict[ProjectId, set[str]] = {}
    fallback = set(graph.diagnostics)
    if full:
        fallback.add("Full verification requested")
    for path in sorted(set(changes)):
        value = path.as_posix()
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Expected a repository-relative change: {path}")
        if path.name in _MANIFEST_NAMES:
            # The old graph may contain a removed edge or project.
            fallback.add(f"Manifest changed: {value}")
            continue
        if any(fnmatchcase(value, pattern) for pattern in policy.get("ignore", [])):
            continue
        owner = graph.catalog.owner_of(path)
        selected: set[ProjectId] = {owner.id} if owner else set()
        matched = False
        for rule in policy.get("rules", []):
            if not any(fnmatchcase(value, pattern) for pattern in rule["paths"]):
                continue
            matched = True
            for project_id in rule.get("projects", []):
                graph.catalog.get(project_id)
                selected.add(project_id)
            ecosystems = set(rule.get("ecosystems", []))
            selected.update(
                project.id
                for project in graph.catalog.projects
                if project.ecosystems & ecosystems
            )
        if not selected and not matched:
            fallback.add(f"Unclassified change: {value}")
        for project_id in selected:
            reasons.setdefault(project_id, set()).add(f"Changed input: {value}")
    if fallback:
        messages = tuple(sorted(fallback))
        return ImpactResult(
            tuple(
                AffectedProject(project, messages) for project in graph.catalog.projects
            ),
            True,
            messages,
        )

    # Traverse reverse edges with a visited set, retaining the reason for each hop.
    pending = list(reasons)
    while pending:
        target = pending.pop()
        for dependency in graph.dependencies:
            if dependency.target != target:
                continue
            source = dependency.source
            if source not in reasons:
                reasons[source] = set()
                pending.append(source)
            reasons[source].add(f"Depends on {target} ({dependency.evidence})")
    return ImpactResult(
        tuple(
            AffectedProject(project, tuple(sorted(reasons[project.id])))
            for project in graph.catalog.projects
            if project.id in reasons
        ),
        False,
    )

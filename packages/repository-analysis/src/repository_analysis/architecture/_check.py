from collections.abc import Mapping
from pathlib import Path

from ..project import Language, ProjectCatalog
from ._adapter import ArchitectureAdapter
from ._layout import project_layout_violations
from ._policy import ArchitecturePolicy, resolve_dependencies, resolve_policy
from ._result import CheckResult, Violation


def check_architecture(
    root: Path,
    catalog: ProjectCatalog,
    policy: ArchitecturePolicy,
    *,
    adapters: Mapping[Language, ArchitectureAdapter],
    language: Language | None = None,
) -> CheckResult:
    root = root.resolve()
    resolved = resolve_policy(catalog, policy)
    rules = resolve_dependencies(root, resolved, adapters)
    violations: list[Violation] = []
    errors: list[str] = []
    if language is not None and language not in adapters:
        raise ValueError(f"Unsupported language: {language}")
    for project in catalog.projects:
        if project.language not in adapters:
            raise ValueError(f"No architecture adapter for {project.language}")

    for key, adapter in adapters.items():
        if language is not None and key != language:
            continue
        projects = {
            project_id: project
            for project_id, project in resolved.projects.items()
            if project.project.language == key
        }
        if not projects:
            continue
        try:
            for project_id, project in projects.items():
                if not adapter.supports_library_allowlist and any(
                    "allowed_libraries" in layer
                    for layer in project.policy.get("layers", {}).values()
                ):
                    raise ValueError(
                        f"{project_id}: {key} does not support allowed_libraries"
                    )
                violations.extend(
                    Violation("layout", message, project_id)
                    for message in project_layout_violations(
                        root / project.project.root,
                        project.policy,
                        set(adapter.suffixes),
                        adapter.ignored_entries,
                    )
                )
            result = adapter.check(
                root, projects, [rule for rule in rules if rule.language == key]
            )
            violations.extend(result.violations)
            errors.extend(result.errors)
        except (OSError, ValueError, SyntaxError) as error:
            errors.append(str(error))
    return CheckResult(tuple(violations), tuple(errors))

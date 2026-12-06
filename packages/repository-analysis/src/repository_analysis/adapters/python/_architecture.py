import importlib.util
import shutil
import sys
import sysconfig
from collections.abc import Mapping, Sequence
from configparser import ConfigParser
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from ...architecture import (
    ArchitectureAdapter,
    CheckResult,
    DependencyRule,
    Endpoint,
    ResolvedProject,
    Violation,
)
from .._process import run_check
from ._module import python_module, python_root_module, source_root
from ._module_imports import module_import_violations
from ._rules import (
    IGNORED_ENTRIES,
    feature_import_violations,
    naming_violations,
    package_export_violations,
)


def _endpoint_module(projects: Mapping[str, ResolvedProject], point: Endpoint) -> str:
    project = projects[point.project].project
    return python_module(project, PurePosixPath(point.path).relative_to(project.root))


def _write_import_contracts(
    path: Path, projects: Mapping[str, ResolvedProject], rules: Sequence[DependencyRule]
) -> None:
    config = ConfigParser(interpolation=None)
    config["importlinter"] = {
        "root_packages": "\n".join(
            python_root_module(resolved.project) for resolved in projects.values()
        )
    }
    for resolved in projects.values():
        project = resolved.project
        if layer_order := resolved.policy.get("dependencies", {}).get("layer_order"):
            layers = resolved.policy.get("layers", {})
            modules = [
                python_module(project, PurePosixPath(layers[key]["path"]))
                for key in layer_order
            ]
            module = python_root_module(project)
            config[f"importlinter:contract:layers:{module}"] = {
                "name": f"{module} dependencies point inward",
                "type": "layers",
                "layers": "\n".join(modules),
            }
    for index, rule in enumerate(rules, start=1):
        if rule.allowed_modules is not None:
            continue
        config[f"importlinter:contract:{index}"] = {
            "name": rule.name,
            "type": "forbidden",
            "source_modules": "\n".join(
                _endpoint_module(projects, point) for point in rule.sources
            ),
            "forbidden_modules": "\n".join(
                _endpoint_module(projects, point) for point in rule.targets
            ),
            "allow_indirect_imports": str(rule.scope == "direct"),
        }
    with path.open("w", encoding="utf-8") as file:
        config.write(file)


def _python_dependencies() -> str:
    lint_imports = shutil.which("lint-imports", path=sysconfig.get_path("scripts"))
    missing = [
        name for name in ("ruff", "grimp") if importlib.util.find_spec(name) is None
    ]
    if not lint_imports:
        missing.append("import-linter")
    if missing or lint_imports is None:
        raise FileNotFoundError(
            f"Missing Python architecture dependencies ({', '.join(missing)}). "
            "Install repository-analysis[architecture]."
        )
    return lint_imports


def _check(
    root: Path, projects: Mapping[str, ResolvedProject], rules: Sequence[DependencyRule]
) -> CheckResult:
    lint_imports = _python_dependencies()
    violations: list[Violation] = []
    errors: list[str] = []

    def collect(result: CheckResult) -> None:
        violations.extend(result.violations)
        errors.extend(result.errors)

    violations.extend(module_import_violations(root, projects, rules))
    for project_id, resolved in projects.items():
        violations.extend(
            Violation("naming", message, project_id)
            for message in naming_violations(root, resolved)
        )
        violations.extend(
            Violation("public-exports", message, project_id)
            for message in package_export_violations(root, resolved)
        )
    with TemporaryDirectory(prefix="repository-analysis-") as directory:
        contracts = Path(directory) / "import-linter.ini"
        _write_import_contracts(contracts, projects, rules)
        collect(
            run_check(
                root,
                [
                    sys.executable,
                    "-m",
                    "ruff",
                    "check",
                    "--select",
                    "N999",
                    "--",
                    *(str(resolved.project.root) for resolved in projects.values()),
                ],
                "python-module-names",
            )
        )
        collect(
            run_check(
                root,
                [lint_imports, "--no-cache", str(contracts)],
                "python-dependencies",
            )
        )
        violations.extend(
            Violation("feature-entry-points", message)
            for message in feature_import_violations(root, list(projects.values()))
        )
    return CheckResult(tuple(violations), tuple(errors))


architecture = ArchitectureAdapter(
    language="python",
    suffixes=frozenset({".py"}),
    dependency_scopes=frozenset({"direct", "transitive"}),
    source_root=source_root,
    check=_check,
    ignored_entries=IGNORED_ENTRIES,
    supports_external_modules=True,
)

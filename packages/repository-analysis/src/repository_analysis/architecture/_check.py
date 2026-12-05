import importlib.util
import json
import shutil
import subprocess
import sys
import sysconfig
from configparser import ConfigParser
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from ..project import Language, ProjectCatalog
from ._layout import project_layout_violations
from ._policy import (
    ArchitecturePolicy,
    DependencyRule,
    ResolvedProject,
    projects_for,
    python_module,
    python_root_module,
    resolve_dependencies,
    resolve_policy,
)
from ._python import (
    feature_import_violations,
    naming_violations,
    package_export_violations,
)


@dataclass(frozen=True)
class Violation:
    rule_id: str
    message: str
    project_id: str | None = None
    path: str | None = None
    line: int | None = None


@dataclass(frozen=True)
class CheckResult:
    violations: tuple[Violation, ...]
    errors: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return not self.violations and not self.errors


def _write_import_contracts(
    path: Path, projects: list[ResolvedProject], rules: list[DependencyRule]
) -> None:
    config = ConfigParser(interpolation=None)
    config["importlinter"] = {
        "root_packages": "\n".join(python_root_module(project) for project in projects)
    }
    for project in projects:
        if layer_order := project.get("dependencies", {}).get("layer_order"):
            layers = project.get("layers", {})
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
        if rule.language != "python":
            continue
        config[f"importlinter:contract:{index}"] = {
            "name": rule.name,
            "type": "forbidden",
            "source_modules": "\n".join(point.module or "" for point in rule.sources),
            "forbidden_modules": "\n".join(
                point.module or "" for point in rule.targets
            ),
            "allow_indirect_imports": str(rule.scope == "direct"),
        }
    with path.open("w", encoding="utf-8") as file:
        config.write(file)


def _run(root: Path, command: list[str], rule: str) -> CheckResult:
    result = subprocess.run(
        command, cwd=root, capture_output=True, text=True, check=False
    )
    message = "\n".join(
        part.strip() for part in (result.stdout, result.stderr) if part.strip()
    )
    if result.returncode == 0:
        return CheckResult(())
    if result.returncode == 1:
        return CheckResult((Violation(rule, message or f"{rule} failed"),))
    return CheckResult((), (f"{rule}: {message or result.returncode}",))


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


def check_architecture(
    root: Path,
    catalog: ProjectCatalog,
    policy: ArchitecturePolicy,
    *,
    language: Language | None = None,
) -> CheckResult:
    root = root.resolve()
    resolved = resolve_policy(catalog, policy)
    rules = resolve_dependencies(resolved)
    violations: list[Violation] = []
    errors: list[str] = []

    def collect(result: CheckResult) -> None:
        violations.extend(result.violations)
        errors.extend(result.errors)

    def add(rule: str, findings: list[str], project_id: str | None = None) -> None:
        violations.extend(Violation(rule, message, project_id) for message in findings)

    try:
        for project_id, project in resolved["projects"].items():
            if language is not None and project["language"] != language:
                continue
            add(
                "layout",
                project_layout_violations(root / project["root"], project),
                project_id,
            )
            if project["language"] == "python":
                add("naming", naming_violations(root, project), project_id)
                add(
                    "public-exports",
                    package_export_violations(root, project),
                    project_id,
                )
        with TemporaryDirectory(prefix="repository-analysis-") as directory:
            temporary = Path(directory)
            if language != "typescript" and (
                projects := projects_for(resolved, "python")
            ):
                lint_imports = _python_dependencies()
                contracts = temporary / "import-linter.ini"
                _write_import_contracts(contracts, projects, rules)
                collect(
                    _run(
                        root,
                        [
                            sys.executable,
                            "-m",
                            "ruff",
                            "check",
                            "--select",
                            "N999",
                            "--",
                            *(project["root"] for project in projects),
                        ],
                        "python-module-names",
                    )
                )
                collect(
                    _run(
                        root,
                        [lint_imports, "--no-cache", str(contracts)],
                        "python-dependencies",
                    )
                )
                add("feature-entry-points", feature_import_violations(root, projects))
            if language != "python" and projects_for(resolved, "typescript"):
                node = shutil.which("node")
                if node is None:
                    raise FileNotFoundError(
                        "Install Node.js and the architecture check's npm dependencies."
                    )
                path = temporary / "policy.json"
                path.write_text(
                    json.dumps(
                        {
                            **resolved,
                            "dependency_rules": [asdict(rule) for rule in rules],
                        }
                    ),
                    encoding="utf-8",
                )
                script = Path(__file__).with_name("_node") / "check.mjs"
                collect(
                    _run(
                        root, [node, str(script), str(path)], "typescript-architecture"
                    )
                )
    except (OSError, ValueError, SyntaxError) as error:
        errors.append(str(error))
    return CheckResult(tuple(violations), tuple(errors))

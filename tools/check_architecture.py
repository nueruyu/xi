import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import sysconfig
from configparser import ConfigParser
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import cast

from architecture_layout import project_layout_violations
from architecture_policy import (
    DEFAULT_POLICY,
    REPOSITORY_ROOT,
    RESOLVED_POLICY_ENV,
    DependencyRule,
    Project,
    load_policy,
    projects_for,
    python_module,
    python_root_module,
    resolve_dependencies,
)

_PYTHON_SETUP = "uv sync --all-packages --dev --locked"
_NODE_SETUP = "npm ci"


def _write_import_contracts(
    path: Path, projects: list[Project], rules: list[DependencyRule]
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


def _python_checks(
    projects: list[Project], rules: list[DependencyRule], temporary: Path
) -> list[tuple[str, list[str]]]:
    lint_imports = shutil.which("lint-imports", path=sysconfig.get_path("scripts"))
    missing = [
        name
        for name in ("ruff", "pytest", "grimp")
        if importlib.util.find_spec(name) is None
    ]
    if not lint_imports:
        missing.append("import-linter")
    if missing or lint_imports is None:
        raise FileNotFoundError(
            f"Missing Python check dependencies ({', '.join(missing)}). Run `{_PYTHON_SETUP}`."
        )

    config = temporary / "import-linter.ini"
    _write_import_contracts(config, projects, rules)
    return [
        (
            "Python module names",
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
        ),
        (
            "Python dependency boundaries",
            [lint_imports, "--no-cache", str(config)],
        ),
        (
            "Python feature imports, exports and symbols",
            [sys.executable, "-m", "pytest", "tests/architecture"],
        ),
    ]


def _web_check(projects: list[Project]) -> tuple[str, list[str]]:
    node = shutil.which("node")
    eslint = REPOSITORY_ROOT / "node_modules" / "eslint" / "bin" / "eslint.js"
    if not node or not eslint.is_file():
        raise FileNotFoundError(
            f"Install Node.js and run `{_NODE_SETUP}` to set up TypeScript checks."
        )
    return "TypeScript architecture", [
        node,
        str(eslint),
        *(f"{project['root']}/**/*.{{ts,tsx}}" for project in projects),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check the xi repository's architecture."
    )
    parser.add_argument(
        "group", choices=("all", "python", "typescript"), default="all", nargs="?"
    )
    parser.add_argument(
        "--policy",
        type=Path,
        default=DEFAULT_POLICY,
        help="Use another architecture policy file.",
    )
    args = parser.parse_args()
    policy_path = cast(Path, args.policy).resolve()
    group = cast(str, args.group)
    try:
        policy = load_policy(policy_path)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Cannot load {policy_path}: {error}", file=sys.stderr)
        return 2

    with TemporaryDirectory(prefix="xi-architecture-") as directory:
        temporary = Path(directory)
        try:
            rules = resolve_dependencies(policy)
            resolved = temporary / "policy.json"
            resolved.write_text(
                json.dumps(
                    {**policy, "dependency_rules": [asdict(rule) for rule in rules]}
                ),
                encoding="utf-8",
            )
            env = {**os.environ, RESOLVED_POLICY_ENV: str(resolved)}
            checks: list[tuple[str, list[str]]] = []
            if group != "typescript" and (projects := projects_for(policy, "python")):
                checks.extend(_python_checks(projects, rules, temporary))
            if group != "python" and (projects := projects_for(policy, "typescript")):
                checks.append(_web_check(projects))
            layout_findings = [
                f"{project_id}: {finding}"
                for project_id, project in policy["projects"].items()
                if group in ("all", project["language"])
                for finding in project_layout_violations(
                    REPOSITORY_ROOT / project["root"], project
                )
            ]
        except FileNotFoundError as error:
            print(f"Architecture setup error: {error}", file=sys.stderr)
            return 2
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Cannot load {policy_path}: {error}", file=sys.stderr)
            return 2

        print(f"Architecture policy: {policy_path}", flush=True)
        print("\n== Project structure ==", flush=True)
        failed: list[str] = []
        if layout_findings:
            print("\n".join(layout_findings), flush=True)
            failed.append("Project structure")
        for name, command in checks:
            print(f"\n== {name} ==", flush=True)
            if (
                subprocess.run(
                    command, cwd=REPOSITORY_ROOT, env=env, check=False
                ).returncode
                != 0
            ):
                failed.append(name)
        if failed:
            print(f"Architecture checks failed: {', '.join(failed)}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import sysconfig
from configparser import ConfigParser
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict, cast

_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_POLICY = _ROOT / ".xi" / "architecture.json"
_PYTHON_SETUP = "uv sync --all-packages --dev --locked"
_NODE_SETUP = "npm ci"


class _PythonImports(TypedDict):
    rootPackages: list[str]
    contracts: list[dict[str, str | bool | list[str]]]


class _PythonPolicy(TypedDict):
    imports: _PythonImports
    moduleNamingRoots: list[str]


class _Policy(TypedDict):
    python: _PythonPolicy


def _write_import_contracts(path: Path, imports: _PythonImports) -> None:
    config = ConfigParser(interpolation=None)
    config["importlinter"] = {"root_packages": "\n".join(imports["rootPackages"])}
    for index, contract in enumerate(imports["contracts"], start=1):
        config[f"importlinter:contract:{index}"] = {
            field: "\n".join(value) if isinstance(value, list) else str(value)
            for field, value in contract.items()
        }
    with path.open("w", encoding="utf-8") as file:
        config.write(file)


def _python_checks(
    policy: _PythonPolicy, temporary: Path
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
    _write_import_contracts(config, policy["imports"])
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
                *policy["moduleNamingRoots"],
            ],
        ),
        (
            "Python dependency boundaries",
            [lint_imports, "--no-cache", str(config)],
        ),
        (
            "Repository structure and Python symbols",
            [sys.executable, "-m", "pytest", "tests/architecture"],
        ),
    ]


def _web_check() -> tuple[str, list[str]]:
    npm = shutil.which("npm")
    if not npm or not (_ROOT / "node_modules" / "eslint" / "package.json").is_file():
        raise FileNotFoundError(
            f"Install Node.js and run `{_NODE_SETUP}` to set up TypeScript checks."
        )
    return "TypeScript architecture", [npm, "run", "web:lint:architecture"]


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
        default=_DEFAULT_POLICY,
        help="Use another architecture policy file.",
    )
    args = parser.parse_args()
    policy_path = cast(Path, args.policy).resolve()
    group = cast(str, args.group)
    env = {**os.environ, "XI_ARCHITECTURE_POLICY": str(policy_path)}

    try:
        policy = cast(_Policy, json.loads(policy_path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        print(f"Cannot load {policy_path}: {error}", file=sys.stderr)
        return 2

    with TemporaryDirectory(prefix="xi-architecture-") as directory:
        try:
            checks = (
                _python_checks(policy["python"], Path(directory))
                if group != "typescript"
                else []
            )
            if group != "python":
                checks.append(_web_check())
        except FileNotFoundError as error:
            print(f"Architecture setup error: {error}", file=sys.stderr)
            return 2
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Cannot load {policy_path}: {error}", file=sys.stderr)
            return 2

        print(f"Architecture policy: {policy_path}", flush=True)
        failed: list[str] = []
        for name, command in checks:
            print(f"\n== {name} ==", flush=True)
            if subprocess.run(command, cwd=_ROOT, env=env, check=False).returncode != 0:
                failed.append(name)
        if failed:
            print(f"Architecture checks failed: {', '.join(failed)}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

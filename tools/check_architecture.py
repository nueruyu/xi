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
from typing import cast

from architecture_policy import (
    DEFAULT_POLICY,
    REPOSITORY_ROOT,
    RESOLVED_POLICY_ENV,
    PythonPolicy,
    load_policy,
    python_module,
)

_PYTHON_SETUP = "uv sync --all-packages --dev --locked"
_NODE_SETUP = "npm ci"


def _write_import_contracts(path: Path, policy: PythonPolicy) -> None:
    imports = policy["imports"]
    layers = {
        layer_id: python_module(Path(layer["path"]))
        for layer_id, layer in policy["layers"].items()
    }
    config = ConfigParser(interpolation=None)
    config["importlinter"] = {"root_packages": "\n".join(imports["root_packages"])}
    if layer_order := imports.get("layer_order"):
        modules = [layers[layer_id] for layer_id in layer_order]
        config["importlinter:contract:layer-order"] = {
            "name": "xi-core dependencies point inward",
            "type": "layers",
            "layers": "\n".join(modules),
        }
    for index, contract in enumerate(imports.get("forbidden", []), start=1):
        scope = contract["scope"]
        if scope not in ("direct", "transitive"):
            raise ValueError(
                f"Invalid dependency scope for {contract['name']}: {scope}"
            )
        targets = [
            *contract.get("to", []),
            *(layers[layer_id] for layer_id in contract.get("to_layers", [])),
        ]
        config[f"importlinter:contract:{index}"] = {
            "name": contract["name"],
            "type": "forbidden",
            "source_modules": "\n".join(contract["from"]),
            "forbidden_modules": "\n".join(targets),
            "allow_indirect_imports": str(scope == "direct"),
        }
    with path.open("w", encoding="utf-8") as file:
        config.write(file)


def _python_checks(
    policy: PythonPolicy, temporary: Path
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
    _write_import_contracts(config, policy)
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
                *policy["module_naming_roots"],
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
    node = shutil.which("node")
    eslint = REPOSITORY_ROOT / "node_modules" / "eslint" / "bin" / "eslint.js"
    if not node or not eslint.is_file():
        raise FileNotFoundError(
            f"Install Node.js and run `{_NODE_SETUP}` to set up TypeScript checks."
        )
    return "TypeScript architecture", [
        node,
        str(eslint),
        "apps/xi-web/**/*.{ts,tsx}",
        "packages/**/*.{ts,tsx}",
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
    except (OSError, ValueError) as error:
        print(f"Cannot load {policy_path}: {error}", file=sys.stderr)
        return 2

    with TemporaryDirectory(prefix="xi-architecture-") as directory:
        temporary = Path(directory)
        try:
            resolved = temporary / "policy.json"
            resolved.write_text(json.dumps(policy), encoding="utf-8")
            env = {**os.environ, RESOLVED_POLICY_ENV: str(resolved)}
            checks = (
                _python_checks(policy["python"], temporary)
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

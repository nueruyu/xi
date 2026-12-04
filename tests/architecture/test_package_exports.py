import ast
from pathlib import Path

import pytest

from tools.architecture_policy import (
    REPOSITORY_ROOT,
    load_resolved_policy,
    projects_for,
)

_POLICY = load_resolved_policy()


def _literal_exports(statements: list[ast.stmt]) -> set[str] | None:
    for statement in reversed(statements):
        if not isinstance(statement, ast.Assign):
            continue
        if not any(
            isinstance(target, ast.Name) and target.id == "__all__"
            for target in statement.targets
        ):
            continue
        if isinstance(statement.value, (ast.List, ast.Tuple)):
            return {
                item.value
                for item in statement.value.elts
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            }
        return None
    return None


def _local_module_parts(
    statement: ast.ImportFrom, package: tuple[str, ...]
) -> tuple[str, ...]:
    if statement.module is None:
        return ()
    parts = tuple(statement.module.split("."))
    if statement.level == 1:
        return parts
    if statement.level == 0 and parts[: len(package)] == package:
        return parts[len(package) :]
    return ()


def _non_private_reexports(init: Path, source_root: Path) -> list[str]:
    package = init.parent.relative_to(source_root).parts
    statements = ast.parse(init.read_bytes(), filename=str(init)).body
    exports = _literal_exports(statements)
    violations: list[str] = []
    for statement in statements:
        if not isinstance(statement, ast.ImportFrom):
            continue
        parts = _local_module_parts(statement, package)
        if not parts or any(part.startswith("_") for part in parts):
            continue
        implementation = init.parent.joinpath(*parts).with_suffix(".py")
        if not implementation.is_file():
            continue
        if exports is None:
            names = [name.name for name in statement.names if name.asname == name.name]
        else:
            names = [
                name.asname or name.name
                for name in statement.names
                if (name.asname or name.name) in exports
            ]
        if names:
            module = implementation.relative_to(init.parent)
            violations.append(
                f"{init}:{statement.lineno}: {', '.join(names)} re-exported from "
                f"{module}; make the implementation private or remove the re-export."
            )
    return violations


def test_package_reexports_use_private_implementation_files() -> None:
    violations: list[str] = []
    for project in projects_for(_POLICY, "python"):
        source_root = REPOSITORY_ROOT / project["root"] / project["source"]
        for init in sorted(source_root.rglob("__init__.py")):
            violations.extend(_non_private_reexports(init, source_root))
    assert not violations, "\n".join(violations)


@pytest.mark.parametrize(
    ("module", "source", "violations"),
    [
        ("model.py", 'from .model import Model\n__all__ = ["Model"]\n', 1),
        (
            "model.py",
            'from example.model import Model as PublicModel\n__all__ = ("PublicModel",)\n',
            1,
        ),
        ("model.py", "from .model import Model as Model\n", 1),
        (
            "model.py",
            "from .model import Model\n\ndef use_model(): return Model()\n",
            0,
        ),
        ("model.py", "from .model import Model as Model\n__all__ = []\n", 0),
        ("_model.py", 'from ._model import Model\n__all__ = ["Model"]\n', 0),
        ("_cases/create.py", "from ._cases.create import Create as Create\n", 0),
        ("cases/create.py", "from .cases.create import Create as Create\n", 1),
        ("api/__init__.py", "from .api import Model as Model\n", 0),
    ],
)
def test_only_flags_explicit_reexports_from_non_private_implementation_files(
    tmp_path: Path, module: str, source: str, violations: int
) -> None:
    package = tmp_path / "example"
    package.mkdir()
    implementation = package / module
    implementation.parent.mkdir(parents=True, exist_ok=True)
    implementation.touch()
    init = package / "__init__.py"
    init.write_text(source, encoding="utf-8")
    assert len(_non_private_reexports(init, tmp_path)) == violations

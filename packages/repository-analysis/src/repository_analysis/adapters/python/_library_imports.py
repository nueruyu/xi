import ast
import sys
from collections.abc import Iterator
from importlib.util import resolve_name
from pathlib import Path, PurePosixPath

from ...architecture import ResolvedProject, Violation
from ._module import python_module, python_root_module
from ._rules import IGNORED_ENTRIES

_STANDARD_LIBRARY = sys.stdlib_module_names | frozenset(sys.builtin_module_names)


def _imports(file: Path, package: str, own_module: str) -> Iterator[tuple[str, int]]:
    for node in ast.walk(ast.parse(file.read_bytes(), filename=str(file))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, node.lineno
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                try:
                    module = resolve_name("." * node.level + module, package)
                except ImportError as error:
                    raise ValueError(f"{file}:{node.lineno}: {error}") from error
            if own_module.startswith(module + "."):
                # A shared namespace is not necessarily part of this project.
                for alias in node.names:
                    yield f"{module}.{alias.name}", node.lineno
            else:
                yield module, node.lineno


def library_import_violations(root: Path, resolved: ResolvedProject) -> list[Violation]:
    project = resolved.project
    project_root = root / project.root
    own_module = python_root_module(project)
    violations: list[Violation] = []
    for layer_id, layer in resolved.policy.get("layers", {}).items():
        allowed = layer.get("allowed_libraries")
        if allowed is None:
            continue
        if any(not name.isidentifier() for name in allowed):
            raise ValueError(
                f"{project.id}:{layer_id}: allowed_libraries must contain "
                "top-level Python import names"
            )
        permitted = _STANDARD_LIBRARY | set(allowed)
        for file in sorted((project_root / layer["path"]).rglob("*.py")):
            relative = file.relative_to(root)
            if IGNORED_ENTRIES.intersection(relative.parts) or not file.is_file():
                continue
            module = python_module(
                project, PurePosixPath(file.relative_to(project_root).as_posix())
            )
            package = (
                module if file.name == "__init__.py" else module.rpartition(".")[0]
            )
            imports = sorted(
                _imports(file, package, own_module), key=lambda item: (item[1], item[0])
            )
            for module, line in imports:
                if module == own_module or module.startswith(own_module + "."):
                    continue
                if module.partition(".")[0] in permitted:
                    continue
                violations.append(
                    Violation(
                        "allowed-libraries",
                        f"{layer_id}: library {module!r} is not allowed",
                        project.id,
                        relative.as_posix(),
                        line,
                    )
                )
    return violations

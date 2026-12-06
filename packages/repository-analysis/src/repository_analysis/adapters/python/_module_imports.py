import ast
import sys
from collections.abc import Iterator, Mapping, Sequence
from functools import cache
from importlib.util import resolve_name
from pathlib import Path, PurePosixPath

from ...architecture import DependencyRule, ResolvedProject, Violation
from ._module import python_module, python_root_module
from ._rules import IGNORED_ENTRIES

_STANDARD_LIBRARY = sys.stdlib_module_names | frozenset(sys.builtin_module_names)


def _matches(module: str, pattern: str) -> bool:
    names = module.split(".")
    parts = pattern.split(".")

    @cache
    def match(name: int, part: int) -> bool:
        if part == len(parts):
            return name == len(names)
        token = parts[part]
        if token == "**":
            return match(name, part + 1) or (
                name < len(names) and match(name + 1, part)
            )
        return (
            name < len(names)
            and (token == "*" or token == names[name])
            and match(name + 1, part + 1)
        )

    return match(0, 0)


def _imports(
    file: Path, package: str, own_module: str
) -> Iterator[tuple[tuple[str, ...], int]]:
    for node in ast.walk(ast.parse(file.read_bytes(), filename=str(file))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield (alias.name,), node.lineno
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                try:
                    module = resolve_name("." * node.level + module, package)
                except ImportError as error:
                    raise ValueError(f"{file}:{node.lineno}: {error}") from error
            for alias in node.names:
                qualified = f"{module}.{alias.name}"
                if own_module.startswith(module + "."):
                    # Importing from a shared namespace does not imply ownership.
                    yield (qualified,), node.lineno
                elif alias.name == "*":
                    yield (module,), node.lineno
                else:
                    yield (module, qualified), node.lineno


def _internal(module: str, own_module: str) -> bool:
    return module == own_module or module.startswith(own_module + ".")


def module_import_violations(
    root: Path,
    projects: Mapping[str, ResolvedProject],
    rules: Sequence[DependencyRule],
) -> list[Violation]:
    violations: list[Violation] = []
    for rule in rules:
        if rule.allowed_modules is None:
            continue
        patterns = rule.allowed_modules
        for pattern in patterns:
            if any(
                not part.isidentifier() and part not in {"*", "**"}
                for part in pattern.split(".")
            ):
                raise ValueError(
                    f"{rule.name}: invalid Python module pattern {pattern!r}"
                )
        visited: set[tuple[str, Path]] = set()
        for point in rule.sources:
            project = projects[point.project].project
            project_root = root / project.root
            own_module = python_root_module(project)
            path = root / point.path
            files = sorted(path.rglob("*.py")) if path.is_dir() else [path]
            for file in files:
                relative = file.relative_to(root)
                key = (project.id, file)
                if (
                    key in visited
                    or IGNORED_ENTRIES.intersection(relative.parts)
                    or not file.is_file()
                    or file.suffix != ".py"
                ):
                    continue
                visited.add(key)
                module = python_module(
                    project, PurePosixPath(file.relative_to(project_root).as_posix())
                )
                package = (
                    module if file.name == "__init__.py" else module.rpartition(".")[0]
                )
                imports = sorted(
                    _imports(file, package, own_module),
                    key=lambda item: (item[1], item[0]),
                )
                for candidates, line in imports:
                    if any(
                        _internal(name, own_module)
                        or name.partition(".")[0] in _STANDARD_LIBRARY
                        or any(_matches(name, pattern) for pattern in patterns)
                        for name in candidates
                    ):
                        continue
                    violations.append(
                        Violation(
                            "allowed-external-modules",
                            f"{rule.name}: module {candidates[-1]!r} is not allowed",
                            project.id,
                            relative.as_posix(),
                            line,
                        )
                    )
    return violations

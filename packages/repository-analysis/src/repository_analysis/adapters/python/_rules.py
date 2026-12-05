import ast
import re
from pathlib import Path, PurePosixPath

from ...architecture import NamingRule, ResolvedProject, layer_children, matching_files
from ._module import python_module, python_root_module


IGNORED_ENTRIES = frozenset({"__pycache__"})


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


def _naming_violations(root: Path, rule: NamingRule) -> list[str]:
    files = sorted(
        file for file in matching_files(root, rule["files"]) if file.suffix == ".py"
    )
    if not files:
        return []
    violations: list[str] = []
    pattern = re.compile(rule["name_pattern"])
    for file in files:
        for declaration in ast.parse(file.read_bytes(), filename=str(file)).body:
            if isinstance(declaration, ast.ClassDef):
                kind = "class"
            elif isinstance(declaration, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "function"
            else:
                continue
            if kind in rule["kinds"] and not pattern.search(declaration.name):
                violations.append(
                    f"{file.relative_to(root)}:{declaration.lineno}: "
                    f"[{rule['id']}] {kind} {declaration.name} must match {pattern.pattern}"
                )
    return violations


def _owner(module: str, units: set[str]) -> str | None:
    while module:
        if module in units:
            return module
        module = module.rpartition(".")[0]
    return None


def _is_private_import(
    importer: str, target: str, units: set[str], public_modules: set[str]
) -> bool:
    owner = _owner(target, units)
    return (
        owner is not None
        and target != owner
        and target not in public_modules
        and _owner(importer, units) != owner
    )


def feature_import_violations(root: Path, projects: list[ResolvedProject]) -> list[str]:
    from grimp import build_graph

    units: set[str] = set()
    public_modules: set[str] = set()
    for project in projects:
        project_root = root / project.project.root
        for layer in project.policy.get("layers", {}).values():
            path = project_root / layer["path"]
            if layer.get("feature_entry") and path.is_dir():
                for unit in layer_children(path, IGNORED_ENTRIES):
                    if unit.is_dir():
                        units.add(
                            python_module(
                                project.project,
                                PurePosixPath(
                                    unit.relative_to(project_root).as_posix()
                                ),
                            )
                        )
        public_modules.update(
            python_module(project.project, PurePosixPath(path))
            for path in project.policy.get("additional_entry_points", [])
        )
    graph = build_graph(
        *(python_root_module(project.project) for project in projects), cache_dir=None
    )
    violations: list[str] = []
    for importer in sorted(graph.modules):
        for target in sorted(graph.find_modules_directly_imported_by(importer)):
            if _is_private_import(importer, target, units, public_modules):
                for detail in graph.get_import_details(
                    importer=importer, imported=target
                ):
                    violations.append(
                        f"{importer}:{detail['line_number']}: use a public entry point instead of {target}"
                    )
    return violations


def package_export_violations(root: Path, project: ResolvedProject) -> list[str]:
    source_root = root / project.project.root / project.project.source
    return [
        finding
        for init in sorted(source_root.rglob("__init__.py"))
        for finding in _non_private_reexports(init, source_root)
    ]


def naming_violations(root: Path, project: ResolvedProject) -> list[str]:
    return [
        finding
        for rule in project.policy.get("naming", [])
        for finding in _naming_violations(root / project.project.root, rule)
    ]

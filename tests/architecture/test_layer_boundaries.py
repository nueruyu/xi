import ast
import json
import os
from pathlib import Path
from typing import TypedDict, cast

import pytest
from grimp import build_graph

_ROOT = Path(__file__).resolve().parents[2]


class _Layout(TypedDict):
    layers: dict[str, list[str]]
    additionalEntryPoints: list[str]


class _PythonImports(TypedDict):
    rootPackages: list[str]


class _PythonLayout(_Layout):
    dtoSuffixes: list[str]
    imports: _PythonImports


class _Architecture(TypedDict):
    python: _PythonLayout
    typescript: _Layout


_POLICY_PATH = Path(
    os.environ.get("XI_ARCHITECTURE_POLICY", _ROOT / ".xi" / "architecture.json")
)
_POLICY = cast(_Architecture, json.loads(_POLICY_PATH.read_text(encoding="utf-8")))


def _layer_children(layer: Path) -> list[Path]:
    return sorted(
        child
        for child in layer.iterdir()
        if child.name != "__pycache__" and not child.name.startswith(".")
    )


def _layout_violations(root: Path, layout: _Layout, entry_name: str) -> list[str]:
    violations: list[str] = []
    units: set[Path] = set()
    for path, layer_files in layout["layers"].items():
        layer = root / path
        if not layer.is_dir():
            violations.append(f"{path}: configured layer does not exist")
            continue
        children = _layer_children(layer)
        for name in sorted(
            set(layer_files) - {p.name for p in children if p.is_file()}
        ):
            violations.append(f"{path}/{name}: configured layer file does not exist")
        for child in children:
            display = child.relative_to(root)
            if child.is_dir():
                units.add(child)
                if not (child / entry_name).is_file():
                    violations.append(f"{display}: missing {entry_name}")
            elif child.name not in (entry_name, *layer_files):
                violations.append(
                    f"{display}: move this file into a unit or declare it"
                )

    suffixes = {".py"} if entry_name == "__init__.py" else {".ts", ".tsx"}
    for path in layout["additionalEntryPoints"]:
        relative = Path(path)
        entry = root / relative
        if (
            relative.is_absolute()
            or relative.as_posix() != path
            or ".." in relative.parts
            or relative.suffix not in suffixes
            or not any(unit in entry.parents for unit in units)
            or not entry.is_file()
        ):
            violations.append(f"{path}: expected an exact file path inside a unit")
    return violations


def _module_name(path: Path) -> str:
    parts = path.with_suffix("").parts
    parts = parts[parts.index("src") + 1 :]
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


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


def test_configured_layers_have_unit_entry_points() -> None:
    violations = [
        *_layout_violations(_ROOT, _POLICY["python"], "__init__.py"),
        *_layout_violations(_ROOT, _POLICY["typescript"], "index.ts"),
    ]
    assert not violations, "\n".join(violations)


def test_python_imports_use_public_feature_entry_points() -> None:
    layout = _POLICY["python"]
    units = {
        _module_name(unit.relative_to(_ROOT))
        for layer in layout["layers"]
        for unit in _layer_children(_ROOT / layer)
        if unit.is_dir()
    }
    public_modules = {_module_name(Path(p)) for p in layout["additionalEntryPoints"]}
    graph = build_graph(*layout["imports"]["rootPackages"], cache_dir=None)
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
    assert not violations, "\n".join(violations)


def test_python_dto_classes_use_role_suffixes() -> None:
    layout = _POLICY["python"]
    suffixes = tuple(layout["dtoSuffixes"])
    violations: list[str] = []
    for path in layout["layers"]:
        layer = _ROOT / path
        if layer.name != "application":
            continue
        for dto in sorted(layer.rglob("_dto.py")):
            display = dto.relative_to(_ROOT)
            if dto.parent.parent != layer:
                violations.append(f"{display}: DTOs belong at the feature root")
            for node in ast.parse(dto.read_bytes(), filename=str(dto)).body:
                if isinstance(node, ast.ClassDef) and not node.name.endswith(suffixes):
                    violations.append(
                        f"{display}:{node.lineno}: {node.name} must end with {', '.join(suffixes)}"
                    )
    assert not violations, "\n".join(violations)


@pytest.mark.parametrize(
    ("importer", "target", "private"),
    [
        ("core.session.hooks", "core.session._dto", False),
        ("api.routes", "core.session", False),
        ("api.routes", "core.session.variants", False),
        ("api.routes", "core.session.variants._internal", True),
        ("api.routes", "core.session._dto", True),
        ("api.routes", "core.session.exceptions", True),
        ("api.routes", "sdk._internal", False),
    ],
)
def test_each_additional_entry_point_is_exact(
    importer: str, target: str, private: bool
) -> None:
    units = {"core.session"}
    public_modules = {"core.session.variants"}
    assert _is_private_import(importer, target, units, public_modules) == private


def test_layout_only_checks_configured_layers_and_exact_paths(tmp_path: Path) -> None:
    for path in (
        "layer/session/index.ts",
        "layer/session/variants/index.ts",
        "layer/shared.ts",
        "layer/loose.ts",
        "layer/run/implementation.ts",
        "unconfigured/loose.ts",
    ):
        file = tmp_path / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    layout: _Layout = {
        "layers": {"layer": ["shared.ts"]},
        "additionalEntryPoints": [
            "layer/session/variants/index.ts",
            "layer/session/variants",
        ],
    }
    assert _layout_violations(tmp_path, layout, "index.ts") == [
        "layer/loose.ts: move this file into a unit or declare it",
        "layer/run: missing index.ts",
        "layer/session/variants: expected an exact file path inside a unit",
    ]

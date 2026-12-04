from fnmatch import fnmatchcase
from pathlib import Path

import pytest
from grimp import build_graph

from tools.architecture_policy import (
    REPOSITORY_ROOT,
    Layout,
    load_resolved_policy,
    python_module,
)

_POLICY = load_resolved_policy()


def _layer_children(layer: Path) -> list[Path]:
    return sorted(child for child in layer.iterdir() if child.name != "__pycache__")


def _layout_violations(root: Path, layout: Layout, suffixes: set[str]) -> list[str]:
    violations: list[str] = []
    units: set[Path] = set()
    for definition in layout["layers"].values():
        path = definition["path"]
        layer = root / path
        if not layer.is_dir():
            violations.append(f"{path}: configured layer does not exist")
            continue
        allowed = definition.get("allowed_entries")
        feature_entry = definition.get("feature_entry")
        for child in _layer_children(layer):
            display = child.relative_to(root)
            directory = child.is_dir()
            if allowed is not None and not any(
                directory == pattern.endswith("/")
                and fnmatchcase(child.name, pattern.removesuffix("/"))
                for pattern in allowed
            ):
                violations.append(f"{display}: layer entry is not allowed")
            if feature_entry and directory:
                units.add(child)
                if not (child / feature_entry).is_file():
                    violations.append(f"{display}: missing {feature_entry}")
    for path in layout.get("additional_entry_points", []):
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
        *_layout_violations(REPOSITORY_ROOT, _POLICY["python"], {".py"}),
        *_layout_violations(REPOSITORY_ROOT, _POLICY["typescript"], {".ts", ".tsx"}),
    ]
    assert not violations, "\n".join(violations)


def test_python_imports_use_public_feature_entry_points() -> None:
    layout = _POLICY["python"]
    units = {
        python_module(unit.relative_to(REPOSITORY_ROOT))
        for layer in layout["layers"].values()
        if layer.get("feature_entry")
        for unit in _layer_children(REPOSITORY_ROOT / layer["path"])
        if unit.is_dir()
    }
    public_modules = {
        python_module(Path(p)) for p in layout.get("additional_entry_points", [])
    }
    graph = build_graph(*layout["imports"]["root_packages"], cache_dir=None)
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
    layout: Layout = {
        "layers": {
            "non_basename_id": {
                "path": "layer",
                "feature_entry": "index.ts",
                "allowed_entries": ["*/", "shared.*"],
            }
        },
        "additional_entry_points": [
            "layer/session/variants/index.ts",
            "layer/session/variants",
        ],
    }
    assert _layout_violations(tmp_path, layout, {".ts"}) == [
        "layer/loose.ts: layer entry is not allowed",
        "layer/run: missing index.ts",
        "layer/session/variants: expected an exact file path inside a unit",
    ]


def test_allowed_entries_optional_and_empty_have_different_meanings(
    tmp_path: Path,
) -> None:
    layer = tmp_path / "flat"
    layer.mkdir()
    (layer / "source.ts").touch()
    (layer / "nested").mkdir()
    permissive: Layout = {"layers": {"composition": {"path": "flat"}}}
    forbidden: Layout = {
        "layers": {"composition": {"path": "flat", "allowed_entries": []}}
    }
    assert _layout_violations(tmp_path, permissive, {".ts"}) == []
    assert _layout_violations(tmp_path, forbidden, {".ts"}) == [
        "flat/nested: layer entry is not allowed",
        "flat/source.ts: layer entry is not allowed",
    ]
    file_only: Layout = {
        "layers": {"composition": {"path": "flat", "allowed_entries": ["*"]}}
    }
    assert _layout_violations(tmp_path, file_only, {".ts"}) == [
        "flat/nested: layer entry is not allowed",
    ]

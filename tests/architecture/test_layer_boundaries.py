from pathlib import Path, PurePosixPath

import pytest
from grimp import build_graph

from tools.architecture_layout import layer_children, layout_violations
from tools.architecture_policy import (
    REPOSITORY_ROOT,
    Layout,
    load_resolved_policy,
    projects_for,
    python_module,
    python_root_module,
)

_POLICY = load_resolved_policy()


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


def test_python_imports_use_public_feature_entry_points() -> None:
    projects = projects_for(_POLICY, "python")
    units: set[str] = set()
    public_modules: set[str] = set()
    for project in projects:
        root = REPOSITORY_ROOT / project["root"]
        for layer in project.get("layers", {}).values():
            path = root / layer["path"]
            if layer.get("feature_entry") and path.is_dir():
                for unit in layer_children(path):
                    if unit.is_dir():
                        units.add(
                            python_module(
                                project,
                                PurePosixPath(unit.relative_to(root).as_posix()),
                            )
                        )
        public_modules.update(
            python_module(project, PurePosixPath(path))
            for path in project.get("additional_entry_points", [])
        )
    graph = build_graph(
        *(python_root_module(project) for project in projects), cache_dir=None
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
    assert layout_violations(tmp_path, layout, {".ts"}) == [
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
    assert layout_violations(tmp_path, permissive, {".ts"}) == []
    assert layout_violations(tmp_path, forbidden, {".ts"}) == [
        "flat/nested: layer entry is not allowed",
        "flat/source.ts: layer entry is not allowed",
    ]
    file_only: Layout = {
        "layers": {"composition": {"path": "flat", "allowed_entries": ["*"]}}
    }
    assert layout_violations(tmp_path, file_only, {".ts"}) == [
        "flat/nested: layer entry is not allowed",
    ]

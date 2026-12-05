from pathlib import Path

import pytest

from repository_analysis.architecture._layout import layout_violations
from repository_analysis.architecture._policy import Layout
from repository_analysis.architecture._python import _is_private_import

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

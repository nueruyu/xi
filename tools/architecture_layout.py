from __future__ import annotations

from fnmatch import fnmatchcase
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tools.architecture_policy import Layout, PlacementRule, Project

_SUFFIXES = {"python": {".py"}, "typescript": {".ts", ".tsx"}}


def layer_children(layer: Path) -> list[Path]:
    return sorted(child for child in layer.iterdir() if child.name != "__pycache__")


def layout_violations(root: Path, layout: Layout, suffixes: set[str]) -> list[str]:
    violations: list[str] = []
    units: set[Path] = set()
    for definition in layout.get("layers", {}).values():
        path = definition["path"]
        layer = root / path
        if not layer.is_dir():
            violations.append(f"{path}: configured layer does not exist")
            continue
        allowed = definition.get("allowed_entries")
        feature_entry = definition.get("feature_entry")
        for child in layer_children(layer):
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


def matching_files(root: Path, patterns: list[str]) -> set[Path]:
    return {
        file for pattern in patterns for file in root.glob(pattern) if file.is_file()
    }


def placement_violations(root: Path, rule: PlacementRule) -> list[str]:
    misplaced = matching_files(root, rule["files"]) - matching_files(
        root, rule["allowed_paths"]
    )
    return [
        f"{file.relative_to(root)}: [{rule['id']}] file path is not allowed"
        for file in sorted(misplaced)
    ]


def project_layout_violations(root: Path, project: Project) -> list[str]:
    return [
        *layout_violations(root, project, _SUFFIXES[project["language"]]),
        *(
            finding
            for rule in project.get("placement", [])
            for finding in placement_violations(root, rule)
        ),
    ]

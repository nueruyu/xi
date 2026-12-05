from __future__ import annotations

from fnmatch import fnmatchcase
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ._policy import Layout, PlacementRule, ProjectPolicy


def layer_children(
    layer: Path, ignored_entries: frozenset[str] = frozenset()
) -> list[Path]:
    return sorted(
        child for child in layer.iterdir() if child.name not in ignored_entries
    )


def layout_violations(
    root: Path,
    layout: Layout,
    suffixes: set[str],
    ignored_entries: frozenset[str] = frozenset(),
) -> list[str]:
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
        for child in layer_children(layer, ignored_entries):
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


def project_layout_violations(
    root: Path,
    policy: ProjectPolicy,
    suffixes: set[str],
    ignored_entries: frozenset[str],
) -> list[str]:
    return [
        *layout_violations(root, policy, suffixes, ignored_entries),
        *(
            finding
            for rule in policy.get("placement", [])
            for finding in placement_violations(root, rule)
        ),
    ]

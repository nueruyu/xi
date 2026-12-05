import re
import tomllib
from pathlib import Path, PurePosixPath
from typing import Any, cast

from ...project import Manifest, ManifestDependency

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*")


def normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def read_python(root: Path, path: PurePosixPath) -> Manifest | None:
    data = tomllib.loads((root / path).read_text(encoding="utf-8"))
    project = data.get("project", {})
    name = project.get("name")
    if not isinstance(name, str):
        return None
    groups = [
        project.get("dependencies", []),
        *project.get("optional-dependencies", {}).values(),
        *data.get("dependency-groups", {}).values(),
        data.get("build-system", {}).get("requires", []),
    ]
    sources = {
        normalize_name(key): value
        for key, value in data.get("tool", {}).get("uv", {}).get("sources", {}).items()
    }
    dependencies: list[ManifestDependency] = []
    diagnostics: list[str] = []
    if {"dependencies", "optional-dependencies"} & set(project.get("dynamic", [])):
        diagnostics.append(f"{path}: dynamic dependencies")
    for group in groups:
        for item in group:
            if isinstance(item, dict) and "include-group" in item:
                continue  # All groups are included.
            if not isinstance(item, str) or not (match := _NAME.match(item.strip())):
                diagnostics.append(f"{path}: unsupported requirement {item!r}")
                continue
            key = normalize_name(match.group())
            raw_source = sources.get(key, {})
            variants = (
                cast(list[dict[str, Any]], raw_source)
                if isinstance(raw_source, list)
                else [cast(dict[str, Any], raw_source)]
            )
            for source in variants:
                local_path = source.get("path")
                dependencies.append(
                    ManifestDependency(
                        key,
                        local_path if isinstance(local_path, str) else None,
                        source.get("workspace") is True or isinstance(local_path, str),
                    )
                )
    return Manifest(
        path, "python", normalize_name(name), tuple(dependencies), tuple(diagnostics)
    )

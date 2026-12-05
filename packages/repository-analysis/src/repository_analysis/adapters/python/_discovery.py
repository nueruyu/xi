import tomllib
from pathlib import Path, PurePosixPath

from ...project import DiscoveryAdapter, Manifest, ProjectId, workspace_members
from ._manifest import read_python

_MANIFEST = "pyproject.toml"


def _workspace_roots(root: Path) -> set[PurePosixPath]:
    path = root / _MANIFEST
    if not path.is_file():
        return set()
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    workspace = data.get("tool", {}).get("uv", {}).get("workspace", {})
    roots = workspace_members(root, workspace.get("members", [])) - workspace_members(
        root, workspace.get("exclude", [])
    )
    if data.get("project", {}).get("name"):
        roots.add(PurePosixPath("."))
    return roots


def _resolve_options(
    root: Path,
    project_id: ProjectId,
    manifest: Manifest | None,
    options: dict[str, object],
) -> dict[str, object]:
    module = options.get(
        "module", (manifest.name if manifest else project_id).replace("-", "_")
    )
    if not isinstance(module, str) or not all(
        part.isidentifier() for part in module.split(".")
    ):
        raise ValueError(f"{root}: expected a Python module name")
    return {**options, "module": module}


discovery = DiscoveryAdapter(
    ecosystem="python",
    language="python",
    manifest_name=_MANIFEST,
    workspace_roots=_workspace_roots,
    read_manifest=read_python,
    resolve_options=_resolve_options,
)

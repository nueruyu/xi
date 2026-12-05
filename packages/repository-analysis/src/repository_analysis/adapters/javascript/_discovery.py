import json
from pathlib import Path, PurePosixPath
from typing import cast

from ...project import (
    DiscoveryAdapter,
    Manifest,
    ProjectId,
    relative_path,
    workspace_members,
)
from ._manifest import read_npm

_MANIFEST = "package.json"


def _workspace_roots(root: Path) -> set[PurePosixPath]:
    path = root / _MANIFEST
    if not path.is_file():
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    workspace = data.get("workspaces")
    if isinstance(workspace, dict):
        workspace = cast(dict[str, object], workspace).get("packages", [])
    if isinstance(workspace, list):
        patterns = cast(list[str], workspace)
        positive = [item for item in patterns if not item.startswith("!")]
        negative = [item[1:] for item in patterns if item.startswith("!")]
        return workspace_members(root, positive) - workspace_members(root, negative)
    return {PurePosixPath(".")} if data.get("name") else set()


def _resolve_options(
    root: Path,
    _project_id: ProjectId,
    _manifest: Manifest | None,
    options: dict[str, object],
) -> dict[str, object]:
    tsconfig = options.get("tsconfig")
    if tsconfig is None and (root / "tsconfig.json").is_file():
        tsconfig = "tsconfig.json"
    if tsconfig is None:
        return dict(options)
    if not isinstance(tsconfig, str):
        raise ValueError(f"{root}: expected a tsconfig path")
    return {**options, "tsconfig": str(relative_path(tsconfig))}


discovery = DiscoveryAdapter(
    ecosystem="npm",
    language="typescript",
    manifest_name=_MANIFEST,
    workspace_roots=_workspace_roots,
    read_manifest=read_npm,
    resolve_options=_resolve_options,
    additional_definition_filenames=frozenset({"pnpm-workspace.yaml"}),
)

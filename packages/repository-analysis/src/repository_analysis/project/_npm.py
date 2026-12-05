import json
from pathlib import Path, PurePosixPath

from ._manifest import Manifest, ManifestDependency


def read_npm(root: Path, path: PurePosixPath) -> Manifest | None:
    data = json.loads((root / path).read_text(encoding="utf-8"))
    name = data.get("name")
    if not isinstance(name, str):
        return None
    dependencies: list[ManifestDependency] = []
    for field in (
        "dependencies",
        "devDependencies",
        "peerDependencies",
        "optionalDependencies",
    ):
        for key, version in data.get(field, {}).items():
            if version.startswith(("file:", "link:")):
                dependencies.append(
                    ManifestDependency(key, version.split(":", 1)[1], True)
                )
            elif version.startswith("npm:"):
                alias = version.removeprefix("npm:")
                dependencies.append(
                    ManifestDependency(
                        alias.rsplit("@", 1)[0] if "@" in alias[1:] else alias
                    )
                )
            else:
                dependencies.append(
                    ManifestDependency(key, local=version.startswith("workspace:"))
                )
    return Manifest(path, "npm", name, tuple(dependencies))

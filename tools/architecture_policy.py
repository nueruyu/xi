import json
import os
import tomllib
from pathlib import Path
from typing import Literal, NotRequired, TypedDict, cast

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POLICY = REPOSITORY_ROOT / ".xi" / "architecture.toml"
RESOLVED_POLICY_ENV = "XI_RESOLVED_ARCHITECTURE_POLICY"


class Layer(TypedDict):
    path: str
    feature_entry: NotRequired[str]
    allowed_entries: NotRequired[list[str]]


class Layout(TypedDict):
    layers: dict[str, Layer]
    additional_entry_points: NotRequired[list[str]]


ForbiddenImport = TypedDict(
    "ForbiddenImport",
    {
        "name": str,
        "from": list[str],
        "to": NotRequired[list[str]],
        "to_layers": NotRequired[list[str]],
        "scope": Literal["direct", "transitive"],
    },
)


class PythonImports(TypedDict):
    root_packages: list[str]
    layer_order: NotRequired[list[str]]
    forbidden: NotRequired[list[ForbiddenImport]]


class PythonPolicy(Layout):
    imports: PythonImports
    module_naming_roots: list[str]


class NamingRule(TypedDict):
    id: str
    files: list[str]
    kinds: list[str]
    name_pattern: str


class PlacementRule(TypedDict):
    id: str
    files: list[str]
    allowed_paths: list[str]


class Policy(TypedDict):
    python: PythonPolicy
    typescript: Layout
    naming: NotRequired[list[NamingRule]]
    placement: NotRequired[list[PlacementRule]]


def load_policy(path: Path) -> Policy:
    with path.open("rb") as file:
        return cast(Policy, tomllib.load(file))


def load_resolved_policy() -> Policy:
    filename = os.environ.get(RESOLVED_POLICY_ENV)
    if not filename:
        return load_policy(DEFAULT_POLICY)
    return cast(Policy, json.loads(Path(filename).read_text(encoding="utf-8")))


def python_module(path: Path) -> str:
    parts = path.with_suffix("").parts
    parts = parts[parts.index("src") + 1 :]
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)

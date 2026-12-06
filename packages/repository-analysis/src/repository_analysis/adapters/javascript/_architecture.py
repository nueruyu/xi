import json
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from ...architecture import (
    ArchitectureAdapter,
    CheckResult,
    DependencyRule,
    ResolvedProject,
)
from ...project import Project
from .._process import run_check


def _source_root(project: Project) -> PurePosixPath:
    return project.source


def _project_payload(resolved: ResolvedProject) -> dict[str, object]:
    project = resolved.project
    return {
        **resolved.policy,
        **resolved.policy.get("options", {}),
        **project.options,
        "root": str(project.root),
        "language": project.language,
        "source": str(project.source),
    }


def _check(
    root: Path, projects: Mapping[str, ResolvedProject], rules: Sequence[DependencyRule]
) -> CheckResult:
    node = shutil.which("node")
    if node is None:
        raise FileNotFoundError(
            "Install Node.js and the architecture check's npm dependencies."
        )
    with TemporaryDirectory(prefix="repository-analysis-") as directory:
        path = Path(directory) / "policy.json"
        path.write_text(
            json.dumps(
                {
                    "projects": {
                        key: _project_payload(project)
                        for key, project in projects.items()
                    },
                    "dependency_rules": [asdict(rule) for rule in rules],
                }
            ),
            encoding="utf-8",
        )
        script = Path(__file__).with_name("_node") / "check.mjs"
        return run_check(
            root, [node, str(script), str(path)], "typescript-architecture"
        )


architecture = ArchitectureAdapter(
    language="typescript",
    suffixes=frozenset({".ts", ".tsx"}),
    dependency_scopes=frozenset({"direct"}),
    source_root=_source_root,
    check=_check,
    supports_external_modules=True,
)

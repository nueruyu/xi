from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath

import pytest
from repository_analysis.architecture import (
    ArchitectureAdapter,
    CheckResult,
    DependencyRule,
    ResolvedProject,
    Violation,
    check_architecture,
)
from repository_analysis.architecture._policy import ArchitecturePolicy
from repository_analysis.impact import analyze_impact
from repository_analysis.project import (
    DiscoveryAdapter,
    Manifest,
    Project,
    ProjectId,
    discover_projects,
)


def test_new_ecosystem_requires_only_adapter_registration(tmp_path: Path) -> None:
    (tmp_path / "example.manifest").write_text("example", encoding="utf-8")

    def read_manifest(root: Path, path: PurePosixPath) -> Manifest:
        return Manifest(path, "example", (root / path).read_text(encoding="utf-8"), ())

    def resolve_options(
        _root: Path,
        _project_id: ProjectId,
        _manifest: Manifest | None,
        options: dict[str, object],
    ) -> dict[str, object]:
        return {**options, "entry": "main.example"}

    discovery = DiscoveryAdapter(
        ecosystem="example",
        language="example",
        manifest_name="example.manifest",
        workspace_roots=lambda root: {PurePosixPath(".")},
        read_manifest=read_manifest,
        resolve_options=resolve_options,
    )
    graph = discover_projects(tmp_path, adapters=(discovery,))
    project = graph.catalog.get("example")
    assert project.language == "example"
    assert project.ecosystems == {"example"}
    assert project.options == {"entry": "main.example"}
    assert graph.definition_filenames == {"example.manifest"}
    assert analyze_impact(graph, [PurePosixPath("example.manifest")]).full
    assert not analyze_impact(graph, [PurePosixPath("main.example")]).full

    seen: list[DependencyRule] = []

    def check(
        _root: Path,
        projects: Mapping[str, ResolvedProject],
        rules: Sequence[DependencyRule],
    ) -> CheckResult:
        assert projects["example"].project is project
        seen.extend(rules)
        return CheckResult((Violation("example-check", "Adapter ran"),))

    def source_root(project: Project) -> PurePosixPath:
        return project.source

    architecture = ArchitectureAdapter(
        language="example",
        suffixes=frozenset({".example"}),
        dependency_scopes=frozenset({"direct"}),
        source_root=source_root,
        check=check,
    )
    policy: ArchitecturePolicy = {
        "projects": {
            "example": {
                "dependencies": {
                    "forbidden": [
                        {
                            "from": [{"path": "main.example"}],
                            "to": [{}],
                            "scope": "direct",
                        }
                    ]
                }
            }
        }
    }
    result = check_architecture(
        tmp_path, graph.catalog, policy, adapters={"example": architecture}
    )
    assert result.violations == (Violation("example-check", "Adapter ran"),)
    assert len(seen) == 1
    assert seen[0].sources[0].path == "main.example"
    assert seen[0].targets[0].path == "."

    invalid_policy: ArchitecturePolicy = {
        "projects": {
            "example": {
                "dependencies": {
                    "forbidden": [
                        {
                            "from": [{"path": "main.example"}],
                            "to": [{}],
                            "scope": "transitive",
                        }
                    ]
                }
            }
        }
    }
    with pytest.raises(ValueError, match="does not support|do not support"):
        check_architecture(
            tmp_path, graph.catalog, invalid_policy, adapters={"example": architecture}
        )

    library_policy: ArchitecturePolicy = {
        "projects": {
            "example": {
                "dependencies": {
                    "allowed": [
                        {
                            "from": [{}],
                            "to": [],
                            "target": "external",
                            "scope": "direct",
                        }
                    ]
                }
            }
        }
    }
    with pytest.raises(ValueError, match="does not support external module rules"):
        check_architecture(
            tmp_path, graph.catalog, library_policy, adapters={"example": architecture}
        )

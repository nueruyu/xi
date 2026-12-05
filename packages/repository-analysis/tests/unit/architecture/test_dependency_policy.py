from pathlib import PurePosixPath

import pytest
from repository_analysis._composition import ARCHITECTURE_ADAPTERS
from repository_analysis.adapters.python._module import python_module
from repository_analysis.architecture._policy import (
    DependencyRule,
    Endpoint,
    Policy,
    ResolvedProject,
    resolve_dependencies,
)
from repository_analysis.project import Project


def project(
    id: str, root: str, language: str, *, source: str = "src", module: str | None = None
) -> Project:
    return Project(
        id,
        PurePosixPath(root),
        language,
        PurePosixPath(source),
        frozenset(),
        (),
        {"module": module} if module else {},
    )


def test_local_dependencies_resolve_layer_ids_and_paths() -> None:
    core = project("core", "packages/core", "python", module="core")
    resolved = ResolvedProject(
        core,
        {
            "layers": {"business": {"path": "src/core/domain"}},
            "dependencies": {
                "forbidden": [
                    {
                        "name": "Business remains independent",
                        "from": [{"layer": "business"}],
                        "to": [{"path": "src/core/persistence.py"}],
                        "scope": "transitive",
                    }
                ]
            },
        },
    )
    assert resolve_dependencies(
        Policy({"core": resolved}, {}), ARCHITECTURE_ADAPTERS
    ) == [
        DependencyRule(
            "python",
            "Business remains independent",
            "transitive",
            (Endpoint("core", "packages/core/src/core/domain"),),
            (Endpoint("core", "packages/core/src/core/persistence.py"),),
        )
    ]
    assert (
        python_module(core, PurePosixPath("src/core/persistence.py"))
        == "core.persistence"
    )


def test_workspace_dependencies_use_each_projects_root() -> None:
    policy = Policy(
        {
            "web": ResolvedProject(project("web", "apps/web", "typescript"), {}),
            "@xi/lib": ResolvedProject(
                project("@xi/lib", "packages/lib", "typescript", source="lib"), {}
            ),
        },
        {
            "dependencies": {
                "forbidden": [
                    {
                        "from": [{"project": "web", "path": "src/components"}],
                        "to": [{"project": "@xi/lib"}],
                        "scope": "direct",
                    }
                ]
            }
        },
    )
    assert resolve_dependencies(policy, ARCHITECTURE_ADAPTERS) == [
        DependencyRule(
            "typescript",
            "Forbidden dependency",
            "direct",
            (Endpoint("web", "apps/web/src/components"),),
            (Endpoint("@xi/lib", "packages/lib/lib"),),
        )
    ]


def test_project_dependencies_cannot_refer_to_another_project() -> None:
    policy = Policy(
        {
            "lib": ResolvedProject(project("lib", "packages/lib", "typescript"), {}),
            "web": ResolvedProject(
                project("web", "apps/web", "typescript"),
                {
                    "dependencies": {
                        "forbidden": [
                            {
                                "from": [{}],
                                "to": [{"project": "lib"}],
                                "scope": "direct",
                            }
                        ]
                    }
                },
            ),
        },
        {},
    )
    with pytest.raises(ValueError, match=r"workspace\.dependencies"):
        resolve_dependencies(policy, ARCHITECTURE_ADAPTERS)

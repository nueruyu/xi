import pytest

from repository_analysis.architecture._policy import (
    DependencyRule,
    Endpoint,
    Policy,
    ResolvedProject,
    resolve_dependencies,
)


def test_local_dependencies_resolve_layer_ids_and_module_files() -> None:
    project: ResolvedProject = {
        "root": "packages/core",
        "language": "python",
        "source": "src",
        "module": "core",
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
    }
    assert resolve_dependencies({"projects": {"core": project}}) == [
        DependencyRule(
            "python",
            "Business remains independent",
            "transitive",
            (Endpoint("core", "packages/core/src/core/domain", "core.domain"),),
            (
                Endpoint(
                    "core", "packages/core/src/core/persistence.py", "core.persistence"
                ),
            ),
        )
    ]


def test_workspace_dependencies_use_each_projects_root() -> None:
    policy: Policy = {
        "projects": {
            "web": {"root": "apps/web", "language": "typescript", "source": "src"},
            "@xi/lib": {
                "root": "packages/lib",
                "language": "typescript",
                "source": "lib",
            },
        },
        "workspace": {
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
    }
    assert resolve_dependencies(policy) == [
        DependencyRule(
            "typescript",
            "Forbidden dependency",
            "direct",
            (Endpoint("web", "apps/web/src/components"),),
            (Endpoint("@xi/lib", "packages/lib/lib"),),
        )
    ]


def test_project_dependencies_cannot_refer_to_another_project() -> None:
    project: ResolvedProject = {
        "root": "packages/lib",
        "language": "typescript",
        "source": "src",
    }
    other: ResolvedProject = {
        "root": "apps/web",
        "language": "typescript",
        "source": "src",
        "dependencies": {
            "forbidden": [{"from": [{}], "to": [{"project": "lib"}], "scope": "direct"}]
        },
    }
    with pytest.raises(ValueError, match=r"workspace\.dependencies"):
        resolve_dependencies({"projects": {"lib": project, "web": other}})

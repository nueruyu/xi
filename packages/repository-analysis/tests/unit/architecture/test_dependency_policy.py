from pathlib import Path, PurePosixPath

import pytest
from repository_analysis._composition import ARCHITECTURE_ADAPTERS
from repository_analysis.adapters.python._module import python_module
from repository_analysis.architecture._policy import (
    DependencyRule,
    Endpoint,
    Policy,
    ResolvedProject,
    resolve_dependencies,
    resolve_feature_dependencies,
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


@pytest.mark.parametrize(
    ("language", "entry"), [("python", "__init__.py"), ("typescript", "index.ts")]
)
def test_feature_dependencies_deny_new_siblings_by_default(
    tmp_path: Path, language: str, entry: str
) -> None:
    core = project("core", "packages/core", language, module="core")
    layer_path = "src/application"
    layer = tmp_path / core.root / layer_path
    for feature in ("run", "session", "shared", "new_feature"):
        directory = layer / feature
        directory.mkdir(parents=True)
        (directory / entry).touch()
    (layer / "shared.py").touch()
    (layer / "run" / "nested").mkdir()
    resolved = ResolvedProject(
        core,
        {
            "layers": {
                "application": {
                    "path": layer_path,
                    "feature_entry": entry,
                    "feature_dependencies": {
                        "shared": ["shared"],
                        "allow": {"session": ["run"]},
                    },
                }
            },
        },
    )
    rules = resolve_feature_dependencies(
        tmp_path, Policy({"core": resolved}, {}), ARCHITECTURE_ADAPTERS
    )
    targets = {
        Path(rule.sources[0].path).name: {
            Path(target.path).name for target in rule.targets
        }
        for rule in rules
    }
    assert targets == {
        "new_feature": {"run", "session"},
        "run": {"new_feature", "session"},
        "session": {"new_feature"},
        "shared": {"new_feature", "run", "session"},
    }
    assert all(rule.scope == "direct" and rule.language == language for rule in rules)


def test_feature_dependencies_require_known_exceptions(tmp_path: Path) -> None:
    core = project("core", "packages/core", "python", module="core")
    folder = tmp_path / core.root / "src/application/run"
    folder.mkdir(parents=True)
    (folder / "__init__.py").touch()
    resolved = ResolvedProject(
        core,
        {
            "layers": {
                "application": {
                    "path": "src/application",
                    "feature_entry": "__init__.py",
                    "feature_dependencies": {"allow": {"run": ["missing"]}},
                }
            },
        },
    )
    with pytest.raises(ValueError, match="unknown feature dependencies: missing"):
        resolve_feature_dependencies(
            tmp_path, Policy({"core": resolved}, {}), ARCHITECTURE_ADAPTERS
        )


def test_features_are_unrestricted_without_opt_in(tmp_path: Path) -> None:
    core = project("core", "packages/core", "python", module="core")
    for feature in ("run", "session"):
        folder = tmp_path / core.root / "src/application" / feature
        folder.mkdir(parents=True)
        (folder / "__init__.py").touch()
    resolved = ResolvedProject(
        core,
        {
            "layers": {
                "application": {
                    "path": "src/application",
                    "feature_entry": "__init__.py",
                }
            },
        },
    )
    assert (
        resolve_feature_dependencies(
            tmp_path, Policy({"core": resolved}, {}), ARCHITECTURE_ADAPTERS
        )
        == []
    )

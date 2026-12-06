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


def test_local_dependencies_resolve_layer_ids_and_paths(tmp_path: Path) -> None:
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
        tmp_path, Policy({"core": resolved}, {}), ARCHITECTURE_ADAPTERS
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


def test_workspace_dependencies_use_each_projects_root(tmp_path: Path) -> None:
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
    assert resolve_dependencies(tmp_path, policy, ARCHITECTURE_ADAPTERS) == [
        DependencyRule(
            "typescript",
            "Forbidden dependency",
            "direct",
            (Endpoint("web", "apps/web/src/components"),),
            (Endpoint("@xi/lib", "packages/lib/lib"),),
        )
    ]


def test_project_dependencies_cannot_refer_to_another_project(tmp_path: Path) -> None:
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
        resolve_dependencies(tmp_path, policy, ARCHITECTURE_ADAPTERS)


@pytest.mark.parametrize(
    ("language", "entry"), [("python", "__init__.py"), ("typescript", "index.ts")]
)
def test_forbidden_globs_exclude_same_paths_and_exception_pairs(
    tmp_path: Path, language: str, entry: str
) -> None:
    core = project("core", "packages/core", language, module="core")
    folder = tmp_path / core.root / "src/core/application"
    for name in ("run", "session", "shared", "new_feature"):
        directory = folder / name
        directory.mkdir(parents=True)
        (directory / entry).touch()
    (folder / f"common{Path(entry).suffix}").touch()
    (folder / "run" / "nested").mkdir()
    pattern = "src/core/application/*/"
    resolved = ResolvedProject(
        core,
        {
            "dependencies": {
                "forbidden": [
                    {
                        "from": [{"path": pattern}],
                        "to": [{"path": pattern}],
                        "scope": "direct",
                        "exclude_same": True,
                        "except": [
                            {"from": pattern, "to": "src/core/application/shared"},
                            {
                                "from": "src/core/application/session",
                                "to": "src/core/application/run",
                            },
                        ],
                    }
                ]
            }
        },
    )
    rules = resolve_dependencies(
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


def test_forbidden_globs_reject_exceptions_outside_matched_paths(
    tmp_path: Path,
) -> None:
    core = project("core", "packages/core", "python", module="core")
    folder = tmp_path / core.root / "src/core/run"
    folder.mkdir(parents=True)
    (folder / "__init__.py").touch()
    resolved = ResolvedProject(
        core,
        {
            "dependencies": {
                "forbidden": [
                    {
                        "from": [{"path": "src/core/*/"}],
                        "to": [{"path": "src/core/*/"}],
                        "scope": "direct",
                        "except": [{"from": "src/core/run", "to": "src/core/missing"}],
                    }
                ]
            }
        },
    )
    with pytest.raises(ValueError, match="exception must select endpoints in the rule"):
        resolve_dependencies(
            tmp_path, Policy({"core": resolved}, {}), ARCHITECTURE_ADAPTERS
        )


def test_forbidden_globs_match_nested_source_files(tmp_path: Path) -> None:
    core = project("core", "packages/core", "python", module="core")
    for name in ("nested/reader.py", "nested/reader.txt", "writer.py"):
        file = tmp_path / core.root / "src/core" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    resolved = ResolvedProject(
        core,
        {
            "dependencies": {
                "forbidden": [
                    {
                        "from": [{"path": "src/core/**/reader.*"}],
                        "to": [{"path": "src/core/writer.py"}],
                        "scope": "transitive",
                    },
                    {
                        "from": [{"path": "src/core/**/absent.py"}],
                        "to": [{"path": "src/core/writer.py"}],
                        "scope": "direct",
                    },
                ]
            }
        },
    )
    assert resolve_dependencies(
        tmp_path, Policy({"core": resolved}, {}), ARCHITECTURE_ADAPTERS
    ) == [
        DependencyRule(
            "python",
            "Forbidden dependency",
            "transitive",
            (Endpoint("core", "packages/core/src/core/nested/reader.py"),),
            (Endpoint("core", "packages/core/src/core/writer.py"),),
        )
    ]


def test_workspace_forbidden_exceptions_accept_project_selectors(
    tmp_path: Path,
) -> None:
    policy = Policy(
        {
            "web": ResolvedProject(project("web", "apps/web", "typescript"), {}),
            "lib": ResolvedProject(project("lib", "packages/lib", "typescript"), {}),
            "ui": ResolvedProject(project("ui", "packages/ui", "typescript"), {}),
        },
        {
            "dependencies": {
                "forbidden": [
                    {
                        "from": [{"project": "web"}],
                        "to": [{"project": "lib"}, {"project": "ui"}],
                        "scope": "direct",
                        "except": [
                            {
                                "from": {"project": "web"},
                                "to": {"project": "ui"},
                            }
                        ],
                    }
                ]
            }
        },
    )
    assert resolve_dependencies(tmp_path, policy, ARCHITECTURE_ADAPTERS) == [
        DependencyRule(
            "typescript",
            "Forbidden dependency",
            "direct",
            (Endpoint("web", "apps/web/src"),),
            (Endpoint("lib", "packages/lib/src"),),
        )
    ]


def test_external_allowlists_resolve_sources_and_keep_empty_targets(
    tmp_path: Path,
) -> None:
    core = project("core", "packages/core", "python", module="core")
    resolved = ResolvedProject(
        core,
        {
            "layers": {"domain": {"path": "src/core/domain"}},
            "dependencies": {
                "allowed": [
                    {
                        "name": "External modules",
                        "from": [{"layer": "domain"}],
                        "to": [{"module": "xi_config.*.aaa"}],
                        "target": "external",
                        "scope": "direct",
                    },
                    {
                        "from": [{"layer": "domain"}],
                        "to": [],
                        "target": "external",
                        "scope": "direct",
                    },
                ]
            },
        },
    )
    assert resolve_dependencies(
        tmp_path, Policy({"core": resolved}, {}), ARCHITECTURE_ADAPTERS
    ) == [
        DependencyRule(
            "python",
            "External modules",
            "direct",
            (Endpoint("core", "packages/core/src/core/domain"),),
            (),
            ("xi_config.*.aaa",),
        ),
        DependencyRule(
            "python",
            "Allowed external dependencies",
            "direct",
            (Endpoint("core", "packages/core/src/core/domain"),),
            (),
            (),
        ),
    ]

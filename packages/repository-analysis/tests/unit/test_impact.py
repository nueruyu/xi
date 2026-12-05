from pathlib import PurePosixPath

from repository_analysis import (
    Dependency,
    Project,
    ProjectCatalog,
    ProjectGraph,
    analyze_impact,
)


def project(id: str, directory: str) -> Project:
    return Project(
        id,
        PurePosixPath(directory),
        "python",
        PurePosixPath("src"),
        frozenset({"python"}),
        (),
    )


def graph() -> ProjectGraph:
    return ProjectGraph(
        ProjectCatalog(
            (
                project("core", "packages/core"),
                project("api", "packages/api"),
                project("app", "apps/app"),
                project("other", "packages/other"),
            )
        ),
        (
            Dependency("api", "core", "manifest"),
            Dependency("app", "api", "manifest"),
        ),
        definition_filenames=frozenset({"package.json", "pyproject.toml"}),
    )


def test_reverse_transitive_dependencies_and_reasons() -> None:
    result = analyze_impact(graph(), [PurePosixPath("packages/core/src/core/model.py")])
    assert not result.full
    assert [item.project.id for item in result.projects] == ["core", "api", "app"]
    assert result.projects[1].reasons == ("Depends on core (manifest)",)
    assert result.projects[2].reasons == ("Depends on api (manifest)",)
    assert graph().dependencies_of("app", transitive=True) == {"api", "core"}


def test_nested_project_owns_its_own_files() -> None:
    catalog = ProjectCatalog((project("outer", "apps"), project("inner", "apps/inner")))
    assert catalog.owner_of(PurePosixPath("apps/inner/main.py")) == catalog.get("inner")
    assert catalog.owner_of(PurePosixPath("outside.py")) is None


def test_cycles_terminate_and_do_not_return_the_starting_project() -> None:
    base = graph()
    cyclic = ProjectGraph(
        base.catalog, (*base.dependencies, Dependency("core", "app", "configured"))
    )
    assert cyclic.dependents_of("core", transitive=True) == {"app", "api"}
    assert (
        len(analyze_impact(cyclic, [PurePosixPath("packages/core/a.py")]).projects) == 3
    )


def test_special_inputs_and_documentation() -> None:
    result = analyze_impact(
        graph(),
        [PurePosixPath("generated.json")],
        {"rules": [{"paths": ["generated.json"], "projects": ["api"]}]},
    )
    assert [item.project.id for item in result.projects] == ["api", "app"]
    assert not analyze_impact(
        graph(), [PurePosixPath("docs/guide.md")], {"ignore": ["docs/**"]}
    ).projects


def test_unknown_and_removed_manifests_require_full_verification() -> None:
    for file in ("unknown.txt", "removed/package.json", "packages/core/pyproject.toml"):
        result = analyze_impact(graph(), [PurePosixPath(file)])
        assert result.full
        assert len(result.projects) == 4
    result = analyze_impact(
        ProjectGraph(
            graph().catalog, graph().dependencies, ("unresolved local dependency",)
        ),
        [],
    )
    assert result.full


def test_lockfile_can_select_an_ecosystem() -> None:
    base = graph()
    web = Project(
        "web",
        PurePosixPath("web"),
        "typescript",
        PurePosixPath("src"),
        frozenset({"npm"}),
        (),
    )
    result = analyze_impact(
        ProjectGraph(ProjectCatalog((*base.catalog.projects, web)), base.dependencies),
        [PurePosixPath("uv.lock")],
        {"rules": [{"paths": ["uv.lock"], "ecosystems": ["python"]}]},
    )
    assert {item.project.id for item in result.projects} == {
        "core",
        "api",
        "app",
        "other",
    }

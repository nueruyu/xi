import json
from pathlib import Path, PurePosixPath

from repository_analysis import analyze_impact, discover_projects


def write(root: Path, path: str, content: str) -> None:
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content, encoding="utf-8")


def test_discovers_mixed_workspace_and_resolves_transitive_and_configured_edges(
    tmp_path: Path,
) -> None:
    write(
        tmp_path,
        "pyproject.toml",
        '[tool.uv.workspace]\nmembers = ["packages/*", "apps/server"]\nexclude = ["packages/excluded"]\n',
    )
    write(
        tmp_path,
        "package.json",
        json.dumps(
            {"name": "workspace", "workspaces": ["apps/web", "packages/shared"]}
        ),
    )
    write(
        tmp_path,
        "packages/core/pyproject.toml",
        '[project]\nname = "Core_Lib"\nversion = "1"\n',
    )
    write(
        tmp_path,
        "packages/shared/pyproject.toml",
        '[project]\nname = "shared"\nversion = "1"\n',
    )
    write(tmp_path, "packages/shared/package.json", '{"name":"shared","version":"1"}')
    write(
        tmp_path, "packages/excluded/pyproject.toml", '[project]\nname = "excluded"\n'
    )
    write(
        tmp_path,
        "apps/server/pyproject.toml",
        '[project]\nname = "server"\ndependencies = ["core-lib[extra]>=1; python_version > \'3.11\'"]\n',
    )
    write(
        tmp_path,
        "apps/web/package.json",
        '{"name":"web","devDependencies":{"shared":"workspace:*"}}',
    )
    graph = discover_projects(
        tmp_path,
        {
            "core": {"root": "packages/core"},
            "shared": {"root": "packages/shared", "dependencies": ["server"]},
        },
    )
    assert not graph.diagnostics
    assert {item.id for item in graph.catalog.projects} == {
        "core",
        "server",
        "shared",
        "web",
    }
    assert graph.catalog.get("shared").ecosystems == {"python", "npm"}
    assert graph.catalog.get("core").options == {"module": "core_lib"}
    assert graph.definition_filenames >= {"pyproject.toml", "package.json"}
    assert graph.dependents_of("core", transitive=True) == {"server", "shared", "web"}
    assert {
        item.project.id
        for item in analyze_impact(
            graph, [PurePosixPath("packages/core/a.py")]
        ).projects
    } == {"core", "server", "shared", "web"}


def test_unresolved_local_dependency_is_conservative(tmp_path: Path) -> None:
    write(
        tmp_path,
        "package.json",
        '{"name":"app","dependencies":{"missing":"workspace:*"}}',
    )
    graph = discover_projects(tmp_path)
    assert graph.diagnostics
    assert analyze_impact(graph, []).full


def test_local_path_and_optional_dependency_are_detected(tmp_path: Path) -> None:
    write(tmp_path, "package.json", '{"name":"root","workspaces":["packages/*"]}')
    write(tmp_path, "packages/lib/package.json", '{"name":"library"}')
    write(
        tmp_path,
        "packages/app/package.json",
        '{"name":"app","optionalDependencies":{"alias":"file:../lib"}}',
    )
    graph = discover_projects(tmp_path)
    assert graph.dependencies_of("app") == {"library"}

import argparse
import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import cast

from ._changes import changed_paths
from ._policy import load_policy
from .architecture import check_architecture
from .impact import ImpactResult, analyze_impact
from .project import Language, Project, discover_projects


def _project_data(project: Project) -> dict[str, object]:
    return {
        "id": project.id,
        "root": project.root.as_posix(),
        "language": project.language,
        "source": project.source.as_posix(),
        "ecosystems": sorted(project.ecosystems),
        "manifests": [path.as_posix() for path in project.manifests],
        "module": project.module,
        "tsconfig": project.tsconfig,
    }


def _impact_data(result: ImpactResult) -> dict[str, object]:
    return {
        "full": result.full,
        "reasons": result.reasons,
        "projects": [
            {**_project_data(affected.project), "reasons": affected.reasons}
            for affected in result.projects
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyze a repository's project structure."
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", type=Path, default=Path.cwd())
    common.add_argument("--policy", type=Path)
    common.add_argument("--format", choices=("json", "text"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("graph", parents=[common])
    affected = commands.add_parser("affected", parents=[common])
    affected.add_argument("--base")
    affected.add_argument("--head", default="HEAD")
    affected.add_argument("--all", action="store_true")
    check = commands.add_parser("check", parents=[common])
    check.add_argument("--language", choices=("python", "typescript"))
    args = parser.parse_args()

    root = cast(Path, args.root).resolve()
    path = cast(Path | None, args.policy)
    try:
        policy = load_policy(root / path if path is not None else None)
        graph = discover_projects(root, policy.get("projects"))
        if args.command == "graph":
            print(
                json.dumps(
                    {
                        "projects": [
                            _project_data(project) for project in graph.catalog.projects
                        ],
                        "dependencies": [
                            asdict(dependency) for dependency in graph.dependencies
                        ],
                        "diagnostics": graph.diagnostics,
                    },
                    indent=2,
                )
            )
            return 0
        if args.command == "affected":
            if not args.all and not args.base:
                parser.error("affected requires --base or --all")
            full = bool(args.all)
            changes = ()
            if not full:
                try:
                    changes = changed_paths(
                        root, cast(str, args.base), cast(str, args.head)
                    )
                except (OSError, subprocess.SubprocessError, UnicodeError) as error:
                    print(
                        f"Cannot resolve changes; running all checks: {error}",
                        file=sys.stderr,
                    )
                    full = True
            result = analyze_impact(graph, changes, policy.get("impact"), full=full)
            if args.format == "text":
                for item in result.projects:
                    print(f"{item.project.id}: {', '.join(item.reasons)}")
            else:
                print(json.dumps(_impact_data(result), indent=2))
            return 0
        result = check_architecture(
            root,
            graph.catalog,
            policy.get("architecture", {}),
            language=cast(Language | None, args.language),
        )
        if args.format == "json":
            print(json.dumps(asdict(result), indent=2))
        else:
            for violation in result.violations:
                prefix = f"{violation.project_id}: " if violation.project_id else ""
                print(f"[{violation.rule_id}] {prefix}{violation.message}")
            for error in result.errors:
                print(f"Architecture check error: {error}", file=sys.stderr)
            if result.passed:
                print("Architecture checks passed.")
        return 2 if result.errors else 0 if result.passed else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Repository analysis failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

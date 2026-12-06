from pathlib import Path, PurePosixPath

import pytest
from repository_analysis.adapters.python._module_imports import module_import_violations
from repository_analysis.architecture import DependencyRule, Endpoint, ResolvedProject
from repository_analysis.project import Project


def _check(
    root: Path, allowed: tuple[str, ...] | None, module: str = "example"
) -> list[tuple[int | None, str]]:
    project = Project(
        "example",
        PurePosixPath("packages/example"),
        "python",
        PurePosixPath("src"),
        frozenset(),
        (),
        {"module": module},
    )
    rules = (
        []
        if allowed is None
        else [
            DependencyRule(
                "python",
                "Application",
                "direct",
                (
                    Endpoint(
                        project.id,
                        f"packages/example/src/{module.replace('.', '/')}/application",
                    ),
                ),
                (),
                allowed,
            )
        ]
    )
    return [
        (item.line, item.message)
        for item in module_import_violations(
            root, {project.id: ResolvedProject(project, {})}, rules
        )
    ]


def _write(root: Path, path: str, source: str) -> None:
    file = root / "packages/example/src" / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(source, encoding="utf-8")


def test_standard_library_own_project_and_module_patterns(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "example/application/run.py",
        """from __future__ import annotations
import sys, os.path
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING
from ..domain import Run
import example.domain
from example import domain
from pydantic import BaseModel
import pydantic.fields as fields
if TYPE_CHECKING:
    from agent_context import Context
def load():
    import sqlite3, other_workspace
import unknown_library
from xi_config.rules import aaa
import xi_config.rules.aaa
import xi_config.rules.extra.aaa
from xi_config import rules, forbidden
""",
    )
    _write(tmp_path, "example/infrastructure/runtime.py", "import agent_context\n")
    assert _check(tmp_path, ("pydantic.**", "xi_config.*.aaa", "xi_config.rules")) == [
        (12, "Application: module 'agent_context.Context' is not allowed"),
        (14, "Application: module 'other_workspace' is not allowed"),
        (15, "Application: module 'unknown_library' is not allowed"),
        (18, "Application: module 'xi_config.rules.extra.aaa' is not allowed"),
        (19, "Application: module 'xi_config.forbidden' is not allowed"),
    ]


def test_star_matches_one_segment_and_from_imports_are_best_effort(
    tmp_path: Path,
) -> None:
    _write(
        tmp_path,
        "example/application/run.py",
        """import package
import package.name
from package import name
from package.name import SomeClass
import package.name.extra
""",
    )
    assert _check(tmp_path, ("package.*",)) == [
        (1, "Application: module 'package' is not allowed"),
        (5, "Application: module 'package.name.extra' is not allowed"),
    ]
    assert _check(tmp_path, ("package.**",)) == []


def test_empty_allowlist_is_different_from_missing(tmp_path: Path) -> None:
    _write(tmp_path, "example/application/run.py", "import external\nimport json\n")
    assert _check(tmp_path, None) == []
    assert len(_check(tmp_path, ())) == 1


def test_shared_namespace_does_not_exempt_other_projects(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "shared/example/application/run.py",
        """from shared import example
from shared import other
from ... import other
from ..domain import Run
import shared.example.domain
import shared.other.domain
""",
    )
    assert _check(tmp_path, (), "shared.example") == [
        (2, "Application: module 'shared.other' is not allowed"),
        (3, "Application: module 'shared.other' is not allowed"),
        (6, "Application: module 'shared.other.domain' is not allowed"),
    ]


def test_distribution_names_are_not_python_module_names(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="invalid Python module pattern"):
        _check(tmp_path, ("agent-context",))

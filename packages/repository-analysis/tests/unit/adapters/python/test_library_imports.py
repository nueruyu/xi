from pathlib import Path, PurePosixPath

import pytest
from repository_analysis.adapters.python._library_imports import (
    library_import_violations,
)
from repository_analysis.architecture import ResolvedProject
from repository_analysis.project import Project


def _project(allowed: list[str] | None, module: str = "example") -> ResolvedProject:
    project = Project(
        "example",
        PurePosixPath("packages/example"),
        "python",
        PurePosixPath("src"),
        frozenset(),
        (),
        {"module": module},
    )
    path = f"src/{module.replace('.', '/')}/application"
    if allowed is not None:
        return ResolvedProject(
            project, {"layers": {"app": {"path": path, "allowed_libraries": allowed}}}
        )
    return ResolvedProject(project, {"layers": {"app": {"path": path}}})


def _write(root: Path, path: str, source: str) -> None:
    file = root / "packages/example/src" / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(source, encoding="utf-8")


def test_allowlist_permits_standard_library_and_own_project(tmp_path: Path) -> None:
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
""",
    )
    _write(tmp_path, "example/infrastructure/runtime.py", "import agent_context\n")
    violations = library_import_violations(tmp_path, _project(["pydantic"]))
    assert [(item.line, item.message) for item in violations] == [
        (12, "app: library 'agent_context' is not allowed"),
        (14, "app: library 'other_workspace' is not allowed"),
        (15, "app: library 'unknown_library' is not allowed"),
    ]
    assert all(
        item.rule_id == "allowed-libraries"
        and item.project_id == "example"
        and item.path == "packages/example/src/example/application/run.py"
        for item in violations
    )


def test_empty_allowlist_is_different_from_missing(tmp_path: Path) -> None:
    _write(tmp_path, "example/application/run.py", "import external\nimport json\n")
    assert library_import_violations(tmp_path, _project(None)) == []
    assert len(library_import_violations(tmp_path, _project([]))) == 1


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
    violations = library_import_violations(tmp_path, _project([], "shared.example"))
    assert [(item.line, item.message) for item in violations] == [
        (2, "app: library 'shared.other' is not allowed"),
        (3, "app: library 'shared.other' is not allowed"),
        (6, "app: library 'shared.other.domain' is not allowed"),
    ]


def test_distribution_names_are_not_python_import_names(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="top-level Python import names"):
        library_import_violations(tmp_path, _project(["agent-context"]))

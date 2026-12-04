import ast
import re
from pathlib import Path

from tools.architecture_layout import matching_files, placement_violations
from tools.architecture_policy import (
    REPOSITORY_ROOT,
    NamingRule,
    PlacementRule,
    load_resolved_policy,
)

_POLICY = load_resolved_policy()


def _naming_violations(root: Path, rule: NamingRule) -> list[str]:
    files = sorted(
        file for file in matching_files(root, rule["files"]) if file.suffix == ".py"
    )
    if not files:
        return []
    violations: list[str] = []
    pattern = re.compile(rule["name_pattern"])
    for file in files:
        for declaration in ast.parse(file.read_bytes(), filename=str(file)).body:
            if isinstance(declaration, ast.ClassDef):
                kind = "class"
            elif isinstance(declaration, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "function"
            else:
                continue
            if kind in rule["kinds"] and not pattern.search(declaration.name):
                violations.append(
                    f"{file.relative_to(root)}:{declaration.lineno}: "
                    f"[{rule['id']}] {kind} {declaration.name} must match {pattern.pattern}"
                )
    return violations


def test_configured_python_names() -> None:
    violations = [
        f"{project_id}: {finding}"
        for project_id, project in _POLICY["projects"].items()
        if project["language"] == "python"
        for rule in project.get("naming", [])
        for finding in _naming_violations(REPOSITORY_ROOT / project["root"], rule)
    ]
    assert not violations, "\n".join(violations)


def test_naming_rule_selects_files_and_declaration_kind(tmp_path: Path) -> None:
    (tmp_path / "api.py").write_text(
        "class AccountResponse: pass\ndef helper(): pass\nclass Incorrect: pass\n",
        encoding="utf-8",
    )
    (tmp_path / "other.py").write_text("class NotChecked: pass\n", encoding="utf-8")
    rule: NamingRule = {
        "id": "output",
        "files": ["api.py"],
        "kinds": ["class"],
        "name_pattern": "Response$",
    }
    assert _naming_violations(tmp_path, rule) == [
        "api.py:3: [output] class Incorrect must match Response$",
    ]


def test_placement_rule_compares_paths_independently_of_names(tmp_path: Path) -> None:
    (tmp_path / "feature/nested").mkdir(parents=True)
    (tmp_path / "feature/nested/_dto.py").touch()
    (tmp_path / "feature/_dto.py").touch()
    rule: PlacementRule = {
        "id": "feature-models",
        "files": ["**/_dto.py"],
        "allowed_paths": ["*/_dto.py"],
    }
    assert placement_violations(tmp_path, rule) == [
        "feature/nested/_dto.py: [feature-models] file path is not allowed",
    ]

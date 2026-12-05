from pathlib import Path

from repository_analysis.adapters.python._rules import _naming_violations
from repository_analysis.architecture._layout import placement_violations
from repository_analysis.architecture._policy import NamingRule, PlacementRule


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

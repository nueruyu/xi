from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .contracts import AnalysisAnswer, DesignProblem, JudgingProblem

SUITE_ID = "design_boundary_review_v1"
_DIRECTORY = Path(__file__).parent
_CASE_DEFINITIONS: tuple[tuple[str, Literal["flawed", "valid"]], ...] = (
    ("review_decision", "flawed"),
    ("invoice_document", "flawed"),
    ("order_lifecycle", "flawed"),
    ("order_delivery", "flawed"),
    ("trading_party", "valid"),
    ("runtime_composition", "valid"),
)


@dataclass(frozen=True, slots=True)
class DesignCase:
    id: str
    kind: Literal["flawed", "valid"]
    problem: DesignProblem
    criteria_text: str
    criterion_ids: tuple[str, ...]


def _load_case(
    case_id: str, kind: Literal["flawed", "valid"]
) -> DesignCase:
    directory = _DIRECTORY / "cases" / case_id
    problem = (directory / "problem.md").read_text(encoding="utf-8")
    criteria = (directory / "criteria.md").read_text(encoding="utf-8")
    ids = tuple(
        line.split("**")[1]
        for line in criteria.splitlines()
        if line.startswith("- **")
    )
    if len(ids) != 4 or len(set(ids)) != 4:
        raise ValueError(f"Expected four unique criteria for {case_id}")
    if not problem.strip() or "~~~python" not in problem:
        raise ValueError(f"Expected requirements and Python design for {case_id}")
    return DesignCase(
        id=case_id,
        kind=kind,
        problem=DesignProblem(description=problem),
        criteria_text=criteria,
        criterion_ids=ids,
    )


CASES = tuple(_load_case(case_id, kind) for case_id, kind in _CASE_DEFINITIONS)
JUDGE_TEMPLATE = (_DIRECTORY / "judge.md").read_text(encoding="utf-8")


def judging_problem(case: DesignCase, answer: AnalysisAnswer) -> JudgingProblem:
    """Build private judge input without exposing the rubric during generation."""
    result = JUDGE_TEMPLATE
    for marker, value in (
        ("{problem}", case.problem.description),
        ("{answer}", answer.result),
        ("{criteria}", case.criteria_text),
    ):
        if result.count(marker) != 1:
            raise ValueError(f"Expected exactly one {marker} placeholder")
        result = result.replace(marker, value)
    return JudgingProblem(description=result)

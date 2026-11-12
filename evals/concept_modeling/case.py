from dataclasses import dataclass
from pathlib import Path

from .contracts import DesignAnswer, DesignProblem, JudgingProblem

SUITE_ID = "concept_design_quality_v5"
INFERENCE_SUITE_ID = "inference_refactoring_code_v2"
_DIRECTORY = Path(__file__).parent
_CASE_IDS = ("inference_refactoring", "webhook_delivery", "document_review_publication")


@dataclass(frozen=True, slots=True)
class DesignCase:
    id: str
    problem: DesignProblem
    criteria_text: str
    criterion_ids: tuple[str, ...]
    judge_template: str


def _load_case(case_id: str) -> DesignCase:
    directory = _DIRECTORY / "cases" / case_id
    problem = (directory / "problem.md").read_text(encoding="utf-8")
    criteria = (directory / "criteria.md").read_text(encoding="utf-8")
    ids = tuple(
        line.split("**")[1] for line in criteria.splitlines() if line.startswith("- **")
    )
    if len(ids) != 4 or len(set(ids)) != 4:
        raise ValueError(f"Expected four unique dimensions for {case_id}")
    if not problem.strip():
        raise ValueError(f"Empty design task for {case_id}")
    return DesignCase(
        id=case_id,
        problem=DesignProblem(description=problem),
        criteria_text=criteria,
        criterion_ids=ids,
        judge_template=(
            (directory / "judge.md").read_text(encoding="utf-8")
            if (directory / "judge.md").exists()
            else JUDGE_TEMPLATE
        ),
    )


JUDGE_TEMPLATE = (_DIRECTORY / "judge.md").read_text(encoding="utf-8")
CASES = tuple(_load_case(case_id) for case_id in _CASE_IDS)
CASE_BY_ID = {case.id: case for case in CASES}


def judging_problem(case: DesignCase, answer: DesignAnswer) -> JudgingProblem:
    """Build private judge input without exposing the rubric during generation."""
    result = case.judge_template
    for marker, value in (
        ("{problem}", case.problem.description),
        ("{answer}", answer.result),
        ("{criteria}", case.criteria_text),
    ):
        if result.count(marker) != 1:
            raise ValueError(f"Expected exactly one {marker} placeholder")
        result = result.replace(marker, value)
    return JudgingProblem(description=result)

from pathlib import Path

from .contracts import AnalysisAnswer, JudgingProblem, ModelingProblem

CASE_ID = "theater_props_fragmented_requirements_v1"
_DIRECTORY = Path(__file__).parent


def _read(name: str) -> str:
    return (_DIRECTORY / name).read_text(encoding="utf-8")


PROBLEM = ModelingProblem(description=_read("problem.md"))
CRITERIA_TEXT = _read("criteria.md")
JUDGE_TEMPLATE = _read("judge.md")
CRITERION_IDS = tuple(
    line.split("**")[1]
    for line in CRITERIA_TEXT.splitlines()
    if line.startswith("- **")
)

if len(CRITERION_IDS) != 12 or len(set(CRITERION_IDS)) != 12:
    raise ValueError("Expected 12 unique evaluation criteria")
if set(CRITERION_IDS) != {
    *(f"P{i:02d}" for i in range(1, 7)),
    *(f"C{i:02d}" for i in range(1, 7)),
}:
    raise ValueError("Unexpected evaluation criterion identifiers")


def judging_problem(answer: AnalysisAnswer) -> JudgingProblem:
    """Build a private evaluation input; never send it to the generation model."""
    result = JUDGE_TEMPLATE
    values = {
        "{problem}": PROBLEM.description,
        "{answer}": answer.result,
        "{criteria}": CRITERIA_TEXT,
    }
    for marker, value in values.items():
        if result.count(marker) != 1:
            raise ValueError(f"Expected exactly one {marker} placeholder")
        result = result.replace(marker, value)
    return JudgingProblem(description=result)

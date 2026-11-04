from dataclasses import dataclass

from .contracts import EvaluationResult


@dataclass(frozen=True, slots=True)
class Grade:
    """Deterministic score of a semantic evaluator's fixed judgments."""

    satisfied: int
    missing: int
    contradicted: int
    uncertain: int
    total: int
    score: float | None
    lower_bound: float
    upper_bound: float


def grade(evaluation: EvaluationResult, criterion_ids: tuple[str, ...]) -> Grade:
    """Validate the rubric coverage and score only the evaluator's verdicts."""
    expected = set(criterion_ids)
    if not criterion_ids or len(expected) != len(criterion_ids):
        raise ValueError("Expected a nonempty set of unique criterion IDs")

    actual = [item.criterion_id for item in evaluation.judgments]
    if len(actual) != len(expected) or set(actual) != expected:
        raise ValueError("Evaluation must judge each criterion exactly once")

    counts = {
        "satisfied": 0,
        "missing": 0,
        "contradicted": 0,
        "uncertain": 0,
    }
    for item in evaluation.judgments:
        counts[item.verdict] += 1
        if item.verdict in ("satisfied", "contradicted") and not (
            item.evidence and item.evidence.strip()
        ):
            raise ValueError(f"Missing evidence for {item.criterion_id}")

    total = len(expected)
    satisfied = counts["satisfied"]
    uncertain = counts["uncertain"]
    return Grade(
        satisfied=satisfied,
        missing=counts["missing"],
        contradicted=counts["contradicted"],
        uncertain=uncertain,
        total=total,
        score=round(satisfied / total, 4) if not uncertain else None,
        lower_bound=round(satisfied / total, 4),
        upper_bound=round((satisfied + uncertain) / total, 4),
    )

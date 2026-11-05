from dataclasses import dataclass

from .contracts import EvaluationResult


@dataclass(frozen=True, slots=True)
class Grade:
    """Mean 1–5 quality rating, retaining bounds for unratable dimensions."""

    total: int
    unrated: int
    rating_sum: int
    score: float | None
    lower_bound: float
    upper_bound: float


def grade(evaluation: EvaluationResult, criterion_ids: tuple[str, ...]) -> Grade:
    """Validate coverage; average quality ratings, not pass/fail criteria."""
    expected = set(criterion_ids)
    if not criterion_ids or len(expected) != len(criterion_ids):
        raise ValueError("Expected nonempty unique dimension IDs")

    actual = [item.criterion_id for item in evaluation.judgments]
    if len(actual) != len(expected) or set(actual) != expected:
        raise ValueError("Evaluation must judge each dimension exactly once")

    total = len(expected)
    unrated = 0
    rating_sum = 0
    for item in evaluation.judgments:
        if item.rating is None:
            unrated += 1
            continue
        rating_sum += item.rating
        if item.rating >= 3 and not (item.evidence and item.evidence.strip()):
            raise ValueError(f"Missing design evidence for {item.criterion_id}")

    return Grade(
        total=total,
        unrated=unrated,
        rating_sum=rating_sum,
        score=round(rating_sum / total, 4) if not unrated else None,
        lower_bound=round((rating_sum + unrated) / total, 4),
        upper_bound=round((rating_sum + 5 * unrated) / total, 4),
    )
